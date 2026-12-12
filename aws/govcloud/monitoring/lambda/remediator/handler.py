"""Remediator function: stops and starts a hung firewall when a high-confidence CloudWatch alarm fires.

Subscribed to the same SNS topic as the notifier. It only acts on ALARM notifications for the alarms listed
in the RULES setting. A mode stored in SSM Parameter Store acts as a kill switch:

    enabled   stop and start the instance
    dry-run   email what would have been done and change nothing
    disabled  do nothing

The decision logic is in decide() and has no AWS calls so it can be tested directly.
"""

import html
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import boto3

ACTION_COLORS = {"restart": "#b54708", "would-restart": "#667085"}
FAILED_COLOR = "#b42318"
FOOTER = "Automated alert from ARL-ITS firewall monitoring. Replies are not monitored."
BOLD_PATTERN = re.compile(r"\*\*(.+?)\*\*")
MINIMUM_MINUTES_BETWEEN_RESTARTS = 60
ACTIVE_FIREWALL_MINIMUM_ENIS = 3
PEER_STATES_THAT_BLOCK_RESTART = {"pending", "stopping", "stopped", "shutting-down"}
STOP_WAIT_DELAY_SECONDS = 5
STOP_WAIT_MAX_ATTEMPTS = 150
START_WAIT_DELAY_SECONDS = 5
START_WAIT_MAX_ATTEMPTS = 24
STALE_STOP_REASON_CODE = "Client.UserInitiatedShutdown"


def log(level, run_id, message):
    """Write one log line in the standard ARL format.

    Args:
        level: Severity label, for example INFO or ERROR.
        run_id: Short identifier that ties together all lines from one invocation.
        message: Text to log.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level:<5}] [{run_id}] {message}")


def parse_alarm(sns_record):
    """Extract the CloudWatch alarm details from one SNS record.

    Args:
        sns_record: One entry from the Records list of an SNS-triggered Lambda event.

    Returns:
        The alarm notification as a dictionary, or None if the message is not an alarm notification.
    """
    try:
        message = json.loads(sns_record["Sns"]["Message"])
    except (KeyError, TypeError, ValueError):
        return None
    if not isinstance(message, dict) or "AlarmName" not in message or "NewStateValue" not in message:
        return None
    return message


def describe_instance(ec2_client, instance_id):
    """Read the fields the decision needs from EC2.

    Args:
        ec2_client: A boto3 EC2 client.
        instance_id: The instance to describe.

    Returns:
        A dictionary with state (str), launch_time (datetime), and eni_count (int).
    """
    instance = ec2_client.describe_instances(InstanceIds=[instance_id])["Reservations"][0]["Instances"][0]
    return {
        "state": instance["State"]["Name"],
        "launch_time": instance["LaunchTime"],
        "eni_count": len(instance.get("NetworkInterfaces", [])),
    }


def decide(rule, instance, peer, mode, now):
    """Decide whether to restart an instance. Pure function with no AWS calls.

    Args:
        rule: Dictionary with trigger ("instance-status" or "management").
        instance: Result of describe_instance for the alarming firewall.
        peer: Result of describe_instance for the other firewall.
        mode: enabled, dry-run, or disabled.
        now: Current time as a timezone-aware datetime.

    Returns:
        A dictionary with action (restart, would-restart, or skip) and reason (str).
    """
    if mode == "disabled":
        return {"action": "skip", "reason": "Auto-restart mode is disabled."}
    if mode not in ("enabled", "dry-run"):
        return {"action": "skip", "reason": f"Unknown auto-restart mode '{mode}'. Treating it as disabled."}
    if instance["state"] != "running":
        return {"action": "skip", "reason": f"Instance is {instance['state']}, not running."}
    if peer["state"] in PEER_STATES_THAT_BLOCK_RESTART:
        return {"action": "skip", "reason": f"The other firewall is {peer['state']}. Another restart may be in progress."}
    age = now - instance["launch_time"]
    if age < timedelta(minutes=MINIMUM_MINUTES_BETWEEN_RESTARTS):
        return {"action": "skip", "reason": f"Instance started {int(age.total_seconds() // 60)} minutes ago. "
                                            f"Minimum is {MINIMUM_MINUTES_BETWEEN_RESTARTS}."}
    is_active = instance["eni_count"] >= ACTIVE_FIREWALL_MINIMUM_ENIS
    if rule["trigger"] == "management" and is_active:
        return {"action": "skip", "reason": "This is the active firewall and the trigger is a management alarm. "
                                            "Alert only. A person decides."}
    action = "restart" if mode == "enabled" else "would-restart"
    role = "active" if is_active else "standby"
    return {"action": action, "reason": f"Trigger {rule['trigger']} on the {role} firewall."}


def restart_instance(ec2_client, run_id, instance_id):
    """Stop an instance, wait until it is stopped, then start it.

    Args:
        ec2_client: A boto3 EC2 client.
        run_id: Identifier for log lines.
        instance_id: The instance to restart.

    Raises:
        botocore.exceptions.WaiterError: If the instance does not stop within the wait limit. It is left
            stopping or stopped and must be started by hand.
        RuntimeError: If the instance does not reach running after the start.
    """
    ec2_client.stop_instances(InstanceIds=[instance_id])
    log("INFO", run_id, f"Stopped an EC2 instance. InstanceId={instance_id} Changes=State: running -> stopping")
    ec2_client.get_waiter("instance_stopped").wait(
        InstanceIds=[instance_id],
        WaiterConfig={"Delay": STOP_WAIT_DELAY_SECONDS, "MaxAttempts": STOP_WAIT_MAX_ATTEMPTS},
    )
    ec2_client.start_instances(InstanceIds=[instance_id])
    log("INFO", run_id, f"Started an EC2 instance. InstanceId={instance_id} Changes=State: stopped -> pending")
    wait_until_running(ec2_client, run_id, instance_id)


def wait_until_running(ec2_client, run_id, instance_id):
    """Poll until an instance that was just started reaches the running state.

    A start call succeeds even when EC2 cannot finish it. On 2026-12-10 the start returned pending and the
    instance fell back to stopped because the role could not create the KMS grant for its encrypted volume.
    The EC2 running waiter does not treat stopped as a failure, so this polls directly.

    On 2026-12-11 the first poll, made in the same second as the start, still returned stopped with the reason
    from our own stop (Client.UserInitiatedShutdown) because EC2 had not registered the start yet. That is not a
    failure, so a stopped state with that reason keeps polling. A real revert carries a different reason, such as
    Client.InvalidKMSKey, and fails immediately.

    Args:
        ec2_client: A boto3 EC2 client.
        run_id: Identifier for log lines.
        instance_id: The instance that was started.

    Raises:
        RuntimeError: If the instance leaves pending for anything other than running, or does not reach
            running within the wait limit.
    """
    state = "pending"
    reason = ""
    for _ in range(START_WAIT_MAX_ATTEMPTS):
        instance = ec2_client.describe_instances(InstanceIds=[instance_id])["Reservations"][0]["Instances"][0]
        state = instance["State"]["Name"]
        reason = instance.get("StateReason", {}).get("Message", "")
        if state == "running":
            log("INFO", run_id, f"EC2 instance is running. InstanceId={instance_id} Changes=State: pending -> running")
            return
        stale_stop_read = state == "stopped" and instance.get("StateReason", {}).get("Code") == STALE_STOP_REASON_CODE
        if state != "pending" and not stale_stop_read:
            break
        time.sleep(START_WAIT_DELAY_SECONDS)
    raise RuntimeError(f"The instance did not reach running after the start. State is {state}. {reason}".strip())


def build_email(alarm_name, rule, instance_id, outcome, error=None):
    """Create the subject, plain-text body, and HTML body of the action email.

    The layout matches the notifier's emails (colored bar, title, details, SUMMARY, footer). The notifier has
    its own copy of this layout because each Lambda is packaged on its own.

    Args:
        alarm_name: Name of the alarm that triggered the action.
        rule: The rule dictionary for the alarm.
        instance_id: The instance acted on.
        outcome: The decide() result.
        error: Error text if the restart failed, otherwise None.

    Returns:
        A tuple of (subject, text_body, html_body).
    """
    label = {"restart": "AUTO-RESTART", "would-restart": "AUTO-RESTART DRY RUN"}[outcome["action"]]
    color = ACTION_COLORS[outcome["action"]]
    if error:
        label = "AUTO-RESTART FAILED"
        color = FAILED_COLOR
    subject = f"[{label}] {rule['firewall']} ({instance_id})"
    details = [("Alarm", alarm_name), ("Firewall", f"{rule['firewall']} ({instance_id})"), ("Reason", outcome["reason"])]
    if error:
        summary = f"**The restart failed. The instance may be left stopped or stopping.** Error: {error}. **Check its state in EC2 and start it if it is stopped.**"
    elif outcome["action"] == "would-restart":
        summary = "Dry run. Nothing was changed. Set the mode to enabled to allow automatic restarts."
    else:
        summary = ("This firewall was stopped and started automatically. **Check that it passes EC2 status checks and "
                   "shows Connected in Panorama.** Find out why it hung. An automatic restart does not fix the cause.")

    text_lines = [f"{name + ':':<10}{value}" for name, value in details]
    text_body = "\n".join(text_lines + ["", "SUMMARY", render_summary_text(summary), "", FOOTER])

    detail_rows = "".join(
        f'<tr><td style="padding:2px 12px 2px 0;color:#475467;">{html.escape(name)}</td>'
        f'<td style="padding:2px 0;">{html.escape(value)}</td></tr>' for name, value in details)
    html_body = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:0;background-color:#f2f4f7;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f2f4f7;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #d0d5dd;font-family:Segoe UI,Arial,sans-serif;color:#101828;">
<tr><td style="background-color:{color};color:#ffffff;padding:14px 24px;font-size:14px;font-weight:bold;letter-spacing:1px;">{html.escape(label)}</td></tr>
<tr><td style="padding:24px 24px 8px 24px;font-size:20px;font-weight:bold;">{html.escape(rule['firewall'])}</td></tr>
<tr><td style="padding:0 24px 20px 24px;font-size:13px;"><table role="presentation" cellpadding="0" cellspacing="0" border="0">{detail_rows}</table></td></tr>
<tr><td style="padding:0 24px 4px 24px;font-size:12px;font-weight:bold;letter-spacing:1px;color:#475467;">SUMMARY</td></tr>
<tr><td style="padding:0 24px 24px 24px;font-size:15px;line-height:22px;">{render_summary_html(summary)}</td></tr>
<tr><td style="padding:14px 24px;border-top:1px solid #eaecf0;font-size:12px;color:#667085;">{html.escape(FOOTER)}</td></tr>
</table>
</td></tr></table>
</body></html>"""
    return subject, text_body, html_body


def split_summary(summary):
    """Split summary text into plain blocks and action blocks.

    Args:
        summary: Summary text where actions are wrapped in double asterisks.

    Returns:
        A list of (text, is_action) tuples in order. Blank pieces are dropped.
    """
    pieces = []
    position = 0
    for match in BOLD_PATTERN.finditer(summary):
        pieces.append((summary[position:match.start()], False))
        pieces.append((match.group(1), True))
        position = match.end()
    pieces.append((summary[position:], False))
    return [(text.strip(), is_action) for text, is_action in pieces if text.strip()]


def render_summary_text(summary):
    """Render the summary for the plain-text body, with each action on its own line.

    Args:
        summary: Summary text that may contain double-asterisk markers.

    Returns:
        Text with a blank line between blocks and no asterisks.
    """
    return "\n\n".join(text for text, _ in split_summary(summary))


def render_summary_html(summary):
    """Render the summary as HTML, with each action as its own bold line.

    Args:
        summary: Summary text that may contain double-asterisk markers.

    Returns:
        HTML-safe markup with one paragraph per block.
    """
    paragraphs = []
    for text, is_action in split_summary(summary):
        content = f"<strong>{html.escape(text)}</strong>" if is_action else html.escape(text)
        paragraphs.append(f'<p style="margin:0 0 12px 0;">{content}</p>')
    return "".join(paragraphs)


def send_email(ses_client, sender, recipients, subject, text_body, html_body):
    """Send a multipart (plain text and HTML) email through SES.

    Args:
        ses_client: A boto3 SESv2 client.
        sender: From address, including an optional display name.
        recipients: List of To addresses.
        subject: Email subject.
        text_body: Plain-text body, shown by clients that do not render HTML.
        html_body: HTML body.

    Returns:
        The SES message ID.
    """
    response = ses_client.send_email(
        FromEmailAddress=sender,
        Destination={"ToAddresses": recipients},
        Content={"Simple": {"Subject": {"Data": subject},
                            "Body": {"Text": {"Data": text_body}, "Html": {"Data": html_body}}}},
    )
    return response["MessageId"]


def handler(event, context):
    """Lambda entry point. Act on firewall alarm notifications.

    Args:
        event: SNS event with a Records list.
        context: Lambda context object. Not used.

    Raises:
        Exception: A failed restart is logged, emailed, and re-raised.
    """
    run_id = uuid4().hex[:6].upper()
    rules = json.loads(os.environ["RULES"])
    sender = os.environ["ALERT_FROM"]
    recipients = [address.strip() for address in os.environ["ALERT_TO"].split(",") if address.strip()]
    ec2_client = boto3.client("ec2")
    ssm_client = boto3.client("ssm")
    ses_client = boto3.client("sesv2")

    for record in event["Records"]:
        alarm = parse_alarm(record)
        if alarm is None or alarm["NewStateValue"] != "ALARM" or alarm["AlarmName"] not in rules:
            log("INFO", run_id, "Ignored a notification that is not an ALARM for a remediation rule.")
            continue

        rule = rules[alarm["AlarmName"]]
        mode = ssm_client.get_parameter(Name=os.environ["MODE_PARAMETER"])["Parameter"]["Value"]
        instance_id = rule["instance_id"]
        instance = describe_instance(ec2_client, instance_id)
        peer = describe_instance(ec2_client, rule["peer_instance_id"])
        outcome = decide(rule, instance, peer, mode, datetime.now(timezone.utc))
        log("INFO", run_id, f"Evaluated a firewall alarm. Alarm={alarm['AlarmName']} InstanceId={instance_id} "
                            f"Mode={mode} Action={outcome['action']} Reason={outcome['reason']}")
        if outcome["action"] == "skip":
            continue

        error = None
        if outcome["action"] == "restart":
            try:
                restart_instance(ec2_client, run_id, instance_id)
            except Exception as failure:
                error = f"{type(failure).__name__}: {failure}"
                log("ERROR", run_id, f"Failed to restart an EC2 instance. InstanceId={instance_id} Error={error}")
        subject, text_body, html_body = build_email(alarm["AlarmName"], rule, instance_id, outcome, error)
        message_id = send_email(ses_client, sender, recipients, subject, text_body, html_body)
        log("INFO", run_id, f"Sent an auto-restart email through SES. InstanceId={instance_id} "
                            f"To={','.join(recipients)} MessageId={message_id}")
        if error:
            raise RuntimeError(error)
