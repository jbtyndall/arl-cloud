"""A CloudWatch alarm notification delivered by SNS."""

import json
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AlertNotification:
    """The parts of an alarm notification the email uses.

    Attributes:
        alarm_name: CloudWatch alarm name.
        new_state: ALARM, OK, or INSUFFICIENT_DATA.
        old_state: The state before the change.
        state_change_time: Timestamp text such as 2026-11-27T15:00:00.000+0000, or None.
        account_id: AWS account ID.
        region: Region name.
    """

    alarm_name: str
    new_state: str
    old_state: str
    state_change_time: Optional[str]
    account_id: str
    region: str

    @staticmethod
    def from_sns_record(sns_record: dict) -> "AlertNotification":
        """Read the alarm from one SNS record.

        Args:
            sns_record: One entry from the Records list of an SNS-triggered Lambda event.

        Returns:
            The notification.

        Raises:
            ValueError: If the SNS message is not a CloudWatch alarm notification.
        """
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
