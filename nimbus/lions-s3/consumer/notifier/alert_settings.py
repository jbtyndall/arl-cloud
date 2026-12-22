"""Settings for the alert notifier, read from the Lambda environment."""

import os
from dataclasses import dataclass
from typing import Dict, List, Optional

from alert_kind import AlertKind


@dataclass(frozen=True)
class AlertSettings:
    """Everything the notifier needs to build and send an email.

    Attributes:
        sender: From address, with no display name.
        recipients: To addresses.
        subject_prefix: Text before the colon in every subject, for example LIONS.
        subjects: Subject text for each alarm kind. A {hours} placeholder is replaced with the alarm's hours.
        alarm_names: Alarm name for each alarm kind.
        hours: The configured hours for the old-messages and stalled alarms.
        ses_sender_role_arn: Role the notifier assumes to send through the central SES identity.
        ses_identity_arn: ARN of the central SES identity.
        consumer_log_group: Log group the copy writes to.
        landing_bucket_name: Landing bucket, shown when it denies a write.
    """

    sender: str
    recipients: List[str]
    subject_prefix: str
    subjects: Dict[AlertKind, str]
    alarm_names: Dict[AlertKind, str]
    hours: Dict[AlertKind, int]
    ses_sender_role_arn: str
    ses_identity_arn: str
    consumer_log_group: str
    landing_bucket_name: str

    @staticmethod
    def from_environment() -> "AlertSettings":
        """Read the settings from environment variables.

        Returns:
            The settings.

        Raises:
            KeyError: If a required variable is missing.
        """
        return AlertSettings(
            sender=os.environ["ALERT_FROM"],
            recipients=[address.strip() for address in os.environ["ALERT_TO"].split(",") if address.strip()],
            subject_prefix=os.environ["SUBJECT_PREFIX"],
            subjects={
                AlertKind.FAILURE: os.environ["FAILURE_SUBJECT"],
                AlertKind.OLD_MESSAGES: os.environ["OLD_MESSAGES_SUBJECT"],
                AlertKind.STALLED: os.environ["STALLED_SUBJECT"],
            },
            alarm_names={
                AlertKind.FAILURE: os.environ["FAILURE_ALARM_NAME"],
                AlertKind.OLD_MESSAGES: os.environ["OLD_MESSAGES_ALARM_NAME"],
                AlertKind.STALLED: os.environ["STALLED_ALARM_NAME"],
            },
            hours={
                AlertKind.OLD_MESSAGES: int(os.environ["OLD_MESSAGES_HOURS"]),
                AlertKind.STALLED: int(os.environ["STALLED_HOURS"]),
            },
            ses_sender_role_arn=os.environ["SES_SENDER_ROLE_ARN"],
            ses_identity_arn=os.environ["SES_IDENTITY_ARN"],
            consumer_log_group=os.environ["CONSUMER_LOG_GROUP"],
            landing_bucket_name=os.environ["LANDING_BUCKET_NAME"],
        )

    def kind_for_alarm(self, alarm_name: str) -> Optional[AlertKind]:
        """Find which alarm kind a CloudWatch alarm name belongs to.

        Args:
            alarm_name: The alarm name from the notification.

        Returns:
            The kind, or None if the name is not one of ours.
        """
        for kind, name in self.alarm_names.items():
            if name == alarm_name:
                return kind
        return None
