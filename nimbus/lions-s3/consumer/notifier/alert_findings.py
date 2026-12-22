"""What the copy's log says about its current state."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from alert_failed_file import AlertFailedFile
from alert_problem import AlertProblem


@dataclass
class AlertFindings:
    """Facts pulled from the copy's log for an alert email.

    Attributes:
        failed_files: Files that are still failing, oldest failure first.
        latest_problem: The most recent failure of any kind, including a failure of the whole run. None if
            nothing failed recently.
        last_saved: When a file was last copied, or None if none was copied in the lookback window.
        last_run: When the copy last started, or None if it did not start in the lookback window.
        files_waiting: Messages waiting in the queue at the last run, or None if unknown.
        oldest_waiting_hours: Age in hours of the oldest waiting message at the last run, or None if unknown.
    """

    failed_files: List[AlertFailedFile] = field(default_factory=list)
    latest_problem: Optional[AlertProblem] = None
    last_saved: Optional[datetime] = None
    last_run: Optional[datetime] = None
    files_waiting: Optional[int] = None
    oldest_waiting_hours: Optional[float] = None
