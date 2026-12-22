"""The outcome of copying one file."""

from enum import Enum


class CopyResult(Enum):
    """What happened when the consumer handled one file.

    Attributes:
        SAVED: The file was written to the landing bucket.
        SKIPPED: The landing bucket already holds this version or a newer one.
    """

    SAVED = "saved"
    SKIPPED = "skipped"
