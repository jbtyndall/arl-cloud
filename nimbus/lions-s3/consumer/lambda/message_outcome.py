"""The outcome of handling one queue message."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class MessageOutcome:
    """What happened to one message.

    Attributes:
        message_id: SQS message ID.
        receipt_handle: Handle needed to delete the message.
        succeeded: True if every file in the message is saved or skipped, or it was a test message.
        files_saved: Files written.
        files_skipped: Files not needed.
        is_test_message: True for an s3:TestEvent.
        age_seconds: Seconds since the partner sent the message, if known.
    """

    message_id: str
    receipt_handle: str
    succeeded: bool
    files_saved: int = 0
    files_skipped: int = 0
    is_test_message: bool = False
    age_seconds: Optional[float] = None
