"""Counts for one run of the consumer."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class RunSummary:
    """What one invocation did.

    Attributes:
        queue_depth: Messages visible in the queue when the run started.
        files_saved: Files written to the landing bucket.
        files_skipped: Files not copied because the landing bucket already had them or something newer.
        files_failed: Files that failed. Their messages stay in the queue and are retried.
        test_messages: s3:TestEvent messages deleted.
        messages_deleted: Messages removed from the queue.
        max_message_age_seconds: Age of the oldest message received this run, or None if none were received.
        key_age_days: Days since the LIONS key was saved in Secrets Manager, or None if unknown.
    """

    queue_depth: int = 0
    files_saved: int = 0
    files_skipped: int = 0
    files_failed: int = 0
    test_messages: int = 0
    messages_deleted: int = 0
    max_message_age_seconds: Optional[float] = None
    key_age_days: Optional[float] = None
