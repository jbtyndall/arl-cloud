"""One failure found in the copy's log."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class AlertProblem:
    """The most recent failure, used to explain why files are late or stuck.

    Attributes:
        category: One of the category values the consumer writes: key_rejected, partner_unreachable,
            landing_denied, or other.
        error: The raw error text.
        occurred_at: When the failure was logged.
    """

    category: str
    error: str
    occurred_at: datetime
