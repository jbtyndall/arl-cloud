"""Notifier function: turns CloudWatch alarm notifications from SNS into plain-English HTML emails sent through SES.

The alarm description (set in the CloudFormation template) carries the summary for each alarm, so this
function stays generic. Text between double asterisks in a description is shown in bold. The function sends
on both ALARM and OK so operators know when a problem clears.
"""

import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import boto3

STATE_WORDS = {"ALARM": "ALARM", "OK": "OK", "INSUFFICIENT_DATA": "NO DATA"}
STATE_COLORS = {"ALARM": "#b42318", "OK": "#067647", "INSUFFICIENT_DATA": "#667085"}
DEFAULT_COLOR = "#667085"
OK_SUMMARY = "Back to normal."
FOOTER = "Automated alert from ARL-ITS firewall monitoring. Replies are not monitored."
BOLD_PATTERN = re.compile(r"\*\*(.+?)\*\*")
FIREWALL_ALARM_PATTERN = re.compile(r"^its-(fw\d+)-")
ACTIVE_FIREWALL_MINIMUM_ENIS = 3
ROLE_ACTIVE = "Active (carrying traffic)"
ROLE_PASSIVE = "Passive (standby, no traffic through this firewall)"
ROLE_UNKNOWN = "Unknown"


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
        The alarm notification as a dictionary.

    Raises:
        ValueError: If the SNS message is not a CloudWatch alarm notification.
    """
    message = json.loads(sns_record["Sns"]["Message"])
    if "AlarmName" not in message or "NewStateValue" not in message:
        raise ValueError("SNS message is not a CloudWatch alarm notification.")
    return message


def nth_sunday(year, month, occurrence):
    """Find the date of the nth Sunday in a month.

    Args:
        year: Four-digit year.
        month: Month number, 1 to 12.
        occurrence: Which Sunday, where 1 is the first.

    Returns:
        The day of the month as an integer.
    """
    first_of_month = datetime(year, month, 1)
    days_to_first_sunday = (6 - first_of_month.weekday()) % 7
    return 1 + days_to_first_sunday + 7 * (occurrence - 1)


def to_eastern(moment_utc):
    """Convert an aware UTC time to US Eastern time.

    The US daylight saving rule is written out here instead of using zoneinfo, because Lambda and Windows
    do not reliably ship a time zone database. Daylight time runs from the second Sunday in March at 2 AM
    local to the first Sunday in November at 2 AM local.

    Args:
        moment_utc: A timezone-aware datetime.

    Returns:
        A tuple of (local naive datetime, zone abbreviation, either EST or EDT).
    """
    utc = moment_utc.astimezone(timezone.utc).replace(tzinfo=None)
    dst_start = datetime(utc.year, 3, nth_sunday(utc.year, 3, 2), 7)
    dst_end = datetime(utc.year, 11, nth_sunday(utc.year, 11, 1), 6)
    if dst_start <= utc < dst_end:
        return utc - timedelta(hours=4), "EDT"
    return utc - timedelta(hours=5), "EST"


def format_time(state_change_time):
    """Convert the CloudWatch state change time to Eastern time for display.

    Args:
        state_change_time: Timestamp text such as 2026-11-27T15:00:00.000+0000, or None.

    Returns:
        A text such as "Nov 27, 2026, 10:00 AM EST". The original text is returned if it cannot be parsed,
        and "unknown" if it is missing.
    """
    if not state_change_time:
        return "unknown"
    try:
        parsed = datetime.strptime(state_change_time, "%Y-%m-%dT%H:%M:%S.%f%z")
    except ValueError:
        return state_change_time
    local, zone = to_eastern(parsed)
    return f"{local.strftime('%b')} {local.day}, {local.year}, {local.strftime('%I:%M %p').lstrip('0')} {zone}"


def summary_for(alarm):
    """Choose the summary text for an alarm notification.

    Args:
        alarm: The alarm notification dictionary from parse_alarm.

    Returns:
        A short fixed line for recoveries, otherwise the alarm description.
    """
    if alarm["NewStateValue"] == "OK":
        return OK_SUMMARY
    return alarm.get("AlarmDescription") or "No description was set on this alarm."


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


def firewall_role(ec2_client, run_id, alarm_name, firewall_instances):
    """Work out whether the firewall an alarm is about is the active or passive HA member right now.

    An active VM-Series firewall in this HA pair holds the data-plane ENIs, so three or more ENIs means active.
    This is the state at the moment the email is built. A failover caused by the alarm itself can already have
    moved the ENIs. A lookup failure returns Unknown and never blocks the email.

    Args:
        ec2_client: A boto3 EC2 client.
        run_id: Identifier for log lines.
        alarm_name: The CloudWatch alarm name, for example its-fw2-management-unreachable.
        firewall_instances: Dictionary mapping a firewall key such as fw2 to its instance ID.

    Returns:
        None if the alarm is not about one firewall, otherwise ROLE_ACTIVE, ROLE_PASSIVE, or ROLE_UNKNOWN.
    """
    match = FIREWALL_ALARM_PATTERN.match(alarm_name)
    if not match:
        return None
    instance_id = firewall_instances.get(match.group(1))
    if not instance_id:
        log("WARN", run_id, f"No instance is configured for an alarm's firewall. Alarm={alarm_name}")
        return ROLE_UNKNOWN
    try:
        instance = ec2_client.describe_instances(InstanceIds=[instance_id])["Reservations"][0]["Instances"][0]
        eni_count = len(instance.get("NetworkInterfaces", []))
    except Exception as error:
        log("WARN", run_id, f"Could not read a firewall's network interfaces. InstanceId={instance_id} "
                            f"Error={type(error).__name__}: {error}")
        return ROLE_UNKNOWN
    return ROLE_ACTIVE if eni_count >= ACTIVE_FIREWALL_MINIMUM_ENIS else ROLE_PASSIVE


def build_email(alarm, role=None):
    """Create the email subject, plain-text body, and HTML body for an alarm notification.

    Args:
        alarm: The alarm notification dictionary from parse_alarm.
        role: Active or passive text from firewall_role, or None to leave the role line out.

    Returns:
        A tuple of (subject, text_body, html_body).
    """
    new_state = alarm["NewStateValue"]
    state = STATE_WORDS.get(new_state, new_state)
    name = alarm["AlarmName"].replace("\r", " ").replace("\n", " ")
    subject = f"[{state}] {name}"
    summary = summary_for(alarm)
    transition = f"{alarm.get('OldStateValue', '?')} -> {new_state}"
    when = format_time(alarm.get("StateChangeTime"))
    where = f"Account {alarm.get('AWSAccountId', 'unknown')}, {alarm.get('Region', 'unknown')}"

    role_text = [f"Role:     {role}"] if role else []
    role_html = f"<br>Role: <strong>{html.escape(role)}</strong>" if role else ""

    text_body = "\n".join([
        f"Alarm:    {name}",
        f"State:    {transition}",
        f"Time:     {when}",
        f"Where:    {where}",
        *role_text,
        "",
        "SUMMARY",
        render_summary_text(summary),
        "",
        FOOTER,
    ])

    color = STATE_COLORS.get(new_state, DEFAULT_COLOR)
    html_body = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:0;background-color:#f2f4f7;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f2f4f7;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #d0d5dd;font-family:Segoe UI,Arial,sans-serif;color:#101828;">
<tr><td style="background-color:{color};color:#ffffff;padding:14px 24px;font-size:14px;font-weight:bold;letter-spacing:1px;">{html.escape(state)}</td></tr>
<tr><td style="padding:24px 24px 8px 24px;font-size:20px;font-weight:bold;">{html.escape(name)}</td></tr>
<tr><td style="padding:0 24px 20px 24px;font-size:13px;color:#475467;">{html.escape(transition)} &nbsp;|&nbsp; {html.escape(when)}<br>{html.escape(where)}{role_html}</td></tr>
<tr><td style="padding:0 24px 4px 24px;font-size:12px;font-weight:bold;letter-spacing:1px;color:#475467;">SUMMARY</td></tr>
<tr><td style="padding:0 24px 24px 24px;font-size:15px;line-height:22px;">{render_summary_html(summary)}</td></tr>
<tr><td style="padding:14px 24px;border-top:1px solid #eaecf0;font-size:12px;color:#667085;">{html.escape(FOOTER)}</td></tr>
</table>
</td></tr></table>
</body></html>"""
    return subject, text_body, html_body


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
    """Lambda entry point. Email every alarm notification in the SNS event.

    Args:
        event: SNS event with a Records list.
        context: Lambda context object. Not used.

    Raises:
        Exception: Any failure is logged and re-raised so Lambda retries the delivery.
    """
    run_id = uuid4().hex[:6].upper()
    sender = os.environ["ALERT_FROM"]
    recipients = [address.strip() for address in os.environ["ALERT_TO"].split(",") if address.strip()]
    ses_client = boto3.client("sesv2")
    ec2_client = boto3.client("ec2")
    firewall_instances = json.loads(os.environ.get("FIREWALL_INSTANCES", "{}"))

    for record in event["Records"]:
        try:
            alarm = parse_alarm(record)
            role = firewall_role(ec2_client, run_id, alarm["AlarmName"], firewall_instances)
            subject, text_body, html_body = build_email(alarm, role)
            message_id = send_email(ses_client, sender, recipients, subject, text_body, html_body)
            log("INFO", run_id, f"Sent an alert email through SES. Alarm={alarm['AlarmName']} "
                                f"State={alarm['NewStateValue']} From={sender} To={','.join(recipients)} "
                                f"MessageId={message_id}")
        except Exception as error:
            log("ERROR", run_id, f"Failed to send an alert email. Error={type(error).__name__}: {error}")
            raise
