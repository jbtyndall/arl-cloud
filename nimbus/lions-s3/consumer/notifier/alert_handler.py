"""Lambda entry point: turns the copy's CloudWatch alarms into plain-language HTML emails sent through SES.

It runs outside the VPC on purpose. The alarm that says the network path is broken must not depend on that
network path to be delivered.
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

import boto3

from alert_content_builder import build_content
from alert_eastern_time import format_moment, parse_state_change_time
from alert_email_renderer import build_subject, render_email
from alert_findings import AlertFindings
from alert_log_reader import AlertLogReader
from alert_notification import AlertNotification
from alert_settings import AlertSettings

SES_SESSION_NAME = "lions-alert-notifier"


def log(level: str, run_id: str, message: str) -> None:
    """Write one log line in the standard ARL format.

    Args:
        level: Severity label, for example INFO or ERROR.
        run_id: Short identifier that ties together all lines from one invocation.
        message: Text to log.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level:<5}] [{run_id}] {message}")


def ses_client_for_sender_role(settings: AlertSettings):
    """Create an SES client that uses the shared ARL-SES-Sender role.

    Args:
        settings: Notifier settings.

    Returns:
        A boto3 SESv2 client with the sender role's temporary credentials.
    """
    credentials = boto3.client("sts").assume_role(
        RoleArn=settings.ses_sender_role_arn, RoleSessionName=SES_SESSION_NAME
    )["Credentials"]
    return boto3.client(
        "sesv2",
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
    )


def read_findings(settings: AlertSettings, run_id: str, anchor: datetime) -> Optional[AlertFindings]:
    """Read what the log says. A failure here must never stop the alert from going out.

    Args:
        settings: Notifier settings.
        run_id: Identifier for log lines.
        anchor: When the alarm changed state.

    Returns:
        The findings, or None if the log could not be read.
    """
    try:
        reader = AlertLogReader(boto3.client("logs"), settings.consumer_log_group)
        return reader.read(anchor, datetime.now(timezone.utc))
    except Exception as error:
        log("WARN", run_id, f"Could not read the copy's log. Error={type(error).__name__}: {error}")
        return None


def lambda_handler(event, context):
    """Email every alarm notification in the SNS event.

    Args:
        event: SNS event with a Records list.
        context: Lambda context object. Not used.

    Raises:
        Exception: Any failure is logged and re-raised so Lambda retries the delivery.
    """
    run_id = uuid4().hex[:6].upper()
    settings = AlertSettings.from_environment()
    ses_client = None

    for record in event["Records"]:
        try:
            notification = AlertNotification.from_sns_record(record)
            kind = settings.kind_for_alarm(notification.alarm_name)
            if kind is None:
                raise ValueError(f"Alarm {notification.alarm_name} is not one of the LIONS alarms.")
            anchor = parse_state_change_time(notification.state_change_time) or datetime.now(timezone.utc)
            is_recovery = notification.new_state == "OK"
            findings = None if is_recovery else read_findings(settings, run_id, anchor)
            content = build_content(kind, is_recovery, settings, findings, anchor)
            subject = build_subject(settings, kind, notification.new_state)
            text_body, html_body = render_email(
                subject,
                notification.new_state,
                f"{notification.old_state} -> {notification.new_state}",
                format_moment(anchor),
                f"Account {notification.account_id}, {notification.region}",
                content,
            )
            ses_client = ses_client or ses_client_for_sender_role(settings)
            response = ses_client.send_email(
                FromEmailAddress=settings.sender,
                FromEmailAddressIdentityArn=settings.ses_identity_arn,
                Destination={"ToAddresses": settings.recipients},
                Content={
                    "Simple": {
                        "Subject": {"Data": subject},
                        "Body": {"Text": {"Data": text_body}, "Html": {"Data": html_body}},
                    }
                },
            )
            log(
                "INFO",
                run_id,
                f"Sent an alert email through SES. Alarm={notification.alarm_name} State={notification.new_state} "
                f"From={settings.sender} To={','.join(settings.recipients)} Subject={subject} "
                f"MessageId={response['MessageId']}",
            )
        except Exception as error:
            log("ERROR", run_id, f"Failed to send an alert email. Error={type(error).__name__}: {error}")
            raise
