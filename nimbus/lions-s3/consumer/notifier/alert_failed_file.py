"""A file that failed to copy."""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class AlertFailedFile:
    """A file that is still failing.

    Attributes:
        key: File name in the LIONS bucket.
        version: File version ID, if there is one.
        category: The failure category the consumer logged.
        error: The raw error text from the latest failure.
        attempt: How many times the file has been tried.
        first_failed: When the first failure was logged.
        last_failed: When the latest failure was logged.
    """

    key: str
    version: Optional[str]
    category: str
    error: str
    attempt: int
    first_failed: datetime
    last_failed: datetime
