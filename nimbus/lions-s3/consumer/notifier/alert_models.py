import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional, Tuple


class AlarmKind(Enum):
    FAILURE = "failure"
    OLD_MESSAGES = "old_messages"
    STALLED = "stalled"


@dataclass(frozen=True)
class AlertNotification:
    alarm_name: str
    new_state: str
    old_state: str
    state_change_time: Optional[str]
    account_id: str
    region: str

    @staticmethod
    def from_sns_record(sns_record: dict) -> "AlertNotification":
        message = json.loads(sns_record["Sns"]["Message"])
        if "AlarmName" not in message or "NewStateValue" not in message:
            raise ValueError("SNS message is not a CloudWatch alarm notification.")
        return AlertNotification(
            alarm_name=message["AlarmName"],
            new_state=message["NewStateValue"],
            old_state=message.get("OldStateValue", "?"),
            state_change_time=message.get("StateChangeTime"),
            account_id=message.get("AWSAccountId", "unknown"),
            region=message.get("Region", "unknown"),
        )


@dataclass(frozen=True)
class FailedFile:
    key: str
    category: str
    error: str
    attempts: int
    first_failed_at: datetime
    last_failed_at: datetime


@dataclass(frozen=True)
class LoggedProblem:
    category: str
    error: str
    occurred_at: datetime


@dataclass
class LogReport:
    failed_files: List[FailedFile] = field(default_factory=list)
    latest_problem: Optional[LoggedProblem] = None
    last_file_saved_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    files_waiting: Optional[int] = None
    oldest_waiting_hours: Optional[float] = None


@dataclass
class EmailContent:
    summary_paragraphs: List[str]
    details_title: str = ""
    detail_groups: List[List[Tuple[str, str]]] = field(default_factory=list)
    note: str = ""
    actions: List[str] = field(default_factory=list)
