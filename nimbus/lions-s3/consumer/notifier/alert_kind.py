"""The three alarms the notifier emails about."""

from enum import Enum


class AlertKind(Enum):
    """Which alarm fired. Each kind has its own summary text and its own subject setting."""

    FAILURE = "failure"
    OLD_MESSAGES = "old_messages"
    STALLED = "stalled"
