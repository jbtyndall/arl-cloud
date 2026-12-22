from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import sys_path_setup

from alert_models import AlarmKind
from alert_settings import AlertSettings

ALARM_CHANGED_AT = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
EASTERN = ZoneInfo("America/New_York")


def alert_settings() -> AlertSettings:
    return AlertSettings(
        sender="alerts@aws.arl.psu.edu",
        recipients=["jbt8@arl.psu.edu"],
        subject_prefix="LIONS",
        subjects={
            AlarmKind.FAILURE: "A file could not be copied",
            AlarmKind.OLD_MESSAGES: "Files are waiting too long to be copied",
            AlarmKind.STALLED: "No files have been copied for {hours} hours",
        },
        alarm_names={
            AlarmKind.FAILURE: "q-failures",
            AlarmKind.OLD_MESSAGES: "q-old-messages",
            AlarmKind.STALLED: "q-stalled",
        },
        alarm_hours={AlarmKind.OLD_MESSAGES: 120, AlarmKind.STALLED: 6},
        ses_sender_role_arn="arn:aws-us-gov:iam::1:role/ARL-SES-Sender-Alerts",
        ses_identity_arn="arn:aws-us-gov:ses:us-gov-west-1:2:identity/aws.arl.psu.edu",
        consumer_log_group="/aws/lambda/q-consumer",
        destination_bucket_name="nimbus-landing",
        time_zone=EASTERN,
        source_dead_letter_receive_limit=5,
        source_retention_days=7,
        log_lookback=timedelta(days=3),
        failed_file_window=timedelta(minutes=30),
        latest_problem_window=timedelta(hours=2),
        transfer_not_running_after=timedelta(minutes=30),
        max_files_listed=10,
    )
