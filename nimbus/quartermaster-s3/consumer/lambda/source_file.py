"""A file in the partner's bucket, identified the way the queue event names it."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SourceFile:
    """One object version in the partner's delivery bucket.

    Attributes:
        key: Decoded object key.
        version_id: Object version ID, or None if the event carried none.
    """

    key: str
    version_id: Optional[str]
