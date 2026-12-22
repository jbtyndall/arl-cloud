"""The reasons a copy can fail, as written to the log and read back by the alert email."""

from enum import Enum


class FailureCategory(str, Enum):
    """Why a copy failed, in terms the alert email can explain to a person.

    The values are written to the log, and the alert notifier matches on them. Do not rename them without
    changing the notifier.
    """

    KEY_REJECTED = "key_rejected"
    PARTNER_UNREACHABLE = "partner_unreachable"
    LANDING_DENIED = "landing_denied"
    OTHER = "other"
