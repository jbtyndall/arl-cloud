from dataclasses import dataclass
from enum import Enum
from typing import Optional


@dataclass(frozen=True)
class SourceFile:
    key: str
    version_id: Optional[str]


class CopyResult(Enum):
    SAVED = "saved"
    SKIPPED = "skipped"


@dataclass
class MessageOutcome:
    message_id: str
    receipt_handle: str
    succeeded: bool = False
    files_saved: int = 0
    files_skipped: int = 0
    is_test_message: bool = False
    age_seconds: Optional[float] = None
    source_file_missing: bool = False

    @property
    def is_finished(self) -> bool:
        return self.succeeded or self.source_file_missing


@dataclass
class RunSummary:
    queue_depth: int = 0
    files_saved: int = 0
    files_skipped: int = 0
    messages_failed: int = 0
    test_messages: int = 0
    messages_deleted: int = 0
    oldest_message_age_seconds: Optional[float] = None
    credentials_age_days: Optional[float] = None
    dead_letter_messages: int = 0
    dead_letter_checks_failed: int = 0
