import os
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from alert_models import AlarmKind


@dataclass(frozen=True)
class AlertSettings:
    sender: str
    recipients: List[str]
    subject_prefix: str
    subjects: Dict[AlarmKind, str]
    alarm_names: Dict[AlarmKind, str]
    alarm_hours: Dict[AlarmKind, int]
    ses_sender_role_arn: str
    ses_identity_arn: str
    consumer_log_group: str
    destination_bucket_name: str
    time_zone: ZoneInfo
    source_dead_letter_receive_limit: int
    source_retention_days: int
    log_lookback: timedelta
    failed_file_window: timedelta
    latest_problem_window: timedelta
    transfer_not_running_after: timedelta
    max_files_listed: int

    @staticmethod
    def from_environment() -> "AlertSettings":
        return AlertSettings(
            sender=os.environ["ALERT_FROM"],
            recipients=[address.strip() for address in os.environ["ALERT_TO"].split(",") if address.strip()],
            subject_prefix=os.environ["SUBJECT_PREFIX"],
            subjects={
                AlarmKind.FAILURE: os.environ["FAILURE_SUBJECT"],
                AlarmKind.OLD_MESSAGES: os.environ["OLD_MESSAGES_SUBJECT"],
                AlarmKind.STALLED: os.environ["STALLED_SUBJECT"],
            },
            alarm_names={
                AlarmKind.FAILURE: os.environ["FAILURE_ALARM_NAME"],
                AlarmKind.OLD_MESSAGES: os.environ["OLD_MESSAGES_ALARM_NAME"],
                AlarmKind.STALLED: os.environ["STALLED_ALARM_NAME"],
            },
            alarm_hours={
                AlarmKind.OLD_MESSAGES: int(os.environ["OLD_MESSAGES_HOURS"]),
                AlarmKind.STALLED: int(os.environ["STALLED_HOURS"]),
            },
            ses_sender_role_arn=os.environ["SES_SENDER_ROLE_ARN"],
            ses_identity_arn=os.environ["SES_IDENTITY_ARN"],
            consumer_log_group=os.environ["CONSUMER_LOG_GROUP"],
            destination_bucket_name=os.environ["DESTINATION_BUCKET_NAME"],
            time_zone=ZoneInfo(os.environ["EMAIL_TIME_ZONE"]),
            source_dead_letter_receive_limit=int(os.environ["SOURCE_DEAD_LETTER_RECEIVE_LIMIT"]),
            source_retention_days=int(os.environ["SOURCE_RETENTION_DAYS"]),
            log_lookback=timedelta(days=int(os.environ["LOG_LOOKBACK_DAYS"])),
            failed_file_window=timedelta(minutes=int(os.environ["FAILED_FILE_WINDOW_MINUTES"])),
            latest_problem_window=timedelta(hours=int(os.environ["LATEST_PROBLEM_WINDOW_HOURS"])),
            transfer_not_running_after=timedelta(minutes=int(os.environ["TRANSFER_NOT_RUNNING_MINUTES"])),
            max_files_listed=int(os.environ["MAX_FILES_LISTED"]),
        )

    def alarm_kind_for(self, alarm_name: str) -> Optional[AlarmKind]:
        return next((kind for kind, name in self.alarm_names.items() if name == alarm_name), None)
