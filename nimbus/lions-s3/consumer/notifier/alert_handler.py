from datetime import datetime, timezone
from typing import Optional

import boto3
from aws_lambda_powertools import Logger

from alert_content import build_content
from alert_email_renderer import build_subject, render_email
from alert_log_reader import AlertLogReader
from alert_models import AlertNotification, LogReport
from alert_settings import AlertSettings
from alert_time import format_moment, parse_state_change_time

RECOVERY_STATE = "OK"

logger = Logger()


@logger.inject_lambda_context
def lambda_handler(event, context):
    settings = AlertSettings.from_environment()
    ses_client = _ses_client_for_sender_role(settings, session_name=context.function_name)

    send_failures = []
    for record in event["Records"]:
        try:
            _send_alert_email(record, settings, ses_client)
        except Exception as error:
            logger.exception("alert_email_failed")
            send_failures.append(error)
    if send_failures:
        raise ExceptionGroup("Some alert emails could not be sent.", send_failures)


def _send_alert_email(sns_record: dict, settings: AlertSettings, ses_client) -> None:
    notification = AlertNotification.from_sns_record(sns_record)
    alarm_kind = settings.alarm_kind_for(notification.alarm_name)
    if alarm_kind is None:
        raise ValueError(f"Alarm {notification.alarm_name} is not one of the LIONS alarms.")
    alarm_changed_at = parse_state_change_time(notification.state_change_time) or datetime.now(timezone.utc)
    is_recovery = notification.new_state == RECOVERY_STATE
    report = None if is_recovery else _read_log_report(settings, alarm_changed_at)

    content = build_content(alarm_kind, is_recovery, settings, report, alarm_changed_at)
    subject = build_subject(settings, alarm_kind, notification.new_state)
    text_body, html_body = render_email(
        subject,
        notification.new_state,
        format_moment(alarm_changed_at, settings.time_zone),
        f"Account {notification.account_id}, {notification.region}",
        content,
    )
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
    logger.info(
        "alert_email_sent",
        alarm=notification.alarm_name,
        state=notification.new_state,
        sender=settings.sender,
        recipients=settings.recipients,
        subject=subject,
        ses_message_id=response["MessageId"],
    )


def _read_log_report(settings: AlertSettings, alarm_changed_at: datetime) -> Optional[LogReport]:
    try:
        return AlertLogReader(boto3.client("logs"), settings).read(alarm_changed_at, datetime.now(timezone.utc))
    except Exception:
        logger.exception("consumer_log_unreadable")
        return None


def _ses_client_for_sender_role(settings: AlertSettings, session_name: str):
    credentials = boto3.client("sts").assume_role(
        RoleArn=settings.ses_sender_role_arn, RoleSessionName=session_name
    )["Credentials"]
    return boto3.client(
        "sesv2",
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
    )
