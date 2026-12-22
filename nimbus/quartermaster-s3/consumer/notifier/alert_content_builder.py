"""Chooses the words for each alarm from what the log says."""

from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from alert_eastern_time import format_moment
from alert_email_content import AlertEmailContent
from alert_findings import AlertFindings
from alert_kind import AlertKind
from alert_problem_text import action_text, problem_text
from alert_settings import AlertSettings

OK_SUMMARY = "Back to normal."
MAX_FILES_LISTED = 10
FILE_ATTEMPT_LIMIT = 5
COPY_NOT_RUNNING_AFTER = timedelta(minutes=30)
UNKNOWN = "unknown"
FAILURE_SUMMARY = (
    "There was an error copying files from the LIONS bucket. A retry will occur every 5 minutes on its own. "
    "Nothing is deleted from the LIONS bucket."
)
OLD_MESSAGES_SUMMARY = (
    "A file has been waiting {hours} hours to be copied from the LIONS bucket. LIONS deletes old file versions "
    "after 7 days, so a file left this long can be lost."
)
STALLED_SUMMARY = (
    "No file has been copied from the LIONS bucket for {hours} hours, and files are waiting. The copy is either "
    "failing or not running."
)
STALLED_PAUSE_NOTE = "This is expected if the copy was paused on purpose."
DETAILS_UNAVAILABLE = "Details could not be retrieved."
NO_DETAILS_FOUND = "No details were found for this failure."
BEHIND_TEXT = "None. Files are being copied, but not fast enough to catch up."
RESTART_ACTION = "Turn the copy schedule back on."


def build_content(
    kind: AlertKind,
    is_recovery: bool,
    settings: AlertSettings,
    findings: Optional[AlertFindings],
    anchor: datetime,
) -> AlertEmailContent:
    """Build the words for one alert.

    Args:
        kind: Which alarm fired.
        is_recovery: True when the alarm went back to OK.
        settings: Notifier settings.
        findings: What the log says, or None if the log could not be read.
        anchor: When the alarm changed state.

    Returns:
        The email content.
    """
    if is_recovery:
        return AlertEmailContent(summary=[OK_SUMMARY])
    if kind is AlertKind.FAILURE:
        return _failure_content(settings, findings)
    if kind is AlertKind.OLD_MESSAGES:
        return _old_messages_content(settings, findings)
    return _stalled_content(settings, findings, anchor)


def _failure_content(settings: AlertSettings, findings: Optional[AlertFindings]) -> AlertEmailContent:
    """Build the failures email.

    Args:
        settings: Notifier settings.
        findings: What the log says, or None if the log could not be read.

    Returns:
        The email content.
    """
    content = AlertEmailContent(summary=[FAILURE_SUMMARY], section_title="PROBLEM")
    if findings is None:
        content.blocks = [[("Problem", DETAILS_UNAVAILABLE)]]
        return content
    if findings.failed_files:
        content.section_title = "FILES THAT FAILED"
        for failed in findings.failed_files[:MAX_FILES_LISTED]:
            name = f"{failed.key} (version {failed.version})" if failed.version else failed.key
            content.blocks.append(
                [
                    ("File", name),
                    ("Problem", problem_text(failed.category, failed.error, settings.landing_bucket_name)),
                    ("Attempt", f"{failed.attempt} (LIONS gives up on a file after {FILE_ATTEMPT_LIMIT} attempts)"),
                    ("First failed", format_moment(failed.first_failed)),
                ]
            )
        extra = len(findings.failed_files) - MAX_FILES_LISTED
        content.note = f"and {extra} more" if extra > 0 else ""
        content.actions = _unique_actions([failed.category for failed in findings.failed_files])
        return content
    if findings.latest_problem:
        problem = findings.latest_problem
        content.blocks = [[("Problem", problem_text(problem.category, problem.error, settings.landing_bucket_name))]]
        content.actions = _unique_actions([problem.category])
        return content
    content.blocks = [[("Problem", NO_DETAILS_FOUND)]]
    return content


def _old_messages_content(settings: AlertSettings, findings: Optional[AlertFindings]) -> AlertEmailContent:
    """Build the old-messages email.

    Args:
        settings: Notifier settings.
        findings: What the log says, or None if the log could not be read.

    Returns:
        The email content.
    """
    hours = settings.hours[AlertKind.OLD_MESSAGES]
    content = AlertEmailContent(summary=[OLD_MESSAGES_SUMMARY.format(hours=hours)], section_title="CURRENT STATUS")
    if findings is None:
        content.blocks = [[("Problem", DETAILS_UNAVAILABLE)]]
        return content
    oldest = f"{findings.oldest_waiting_hours:.1f} hours" if findings.oldest_waiting_hours is not None else UNKNOWN
    problem_line, actions = _last_problem(settings, findings, BEHIND_TEXT)
    content.blocks = [
        [
            ("Oldest file waiting", oldest),
            ("Files waiting", _count(findings.files_waiting)),
            ("Last problem", problem_line),
        ]
    ]
    content.actions = actions
    return content


def _stalled_content(settings: AlertSettings, findings: Optional[AlertFindings], anchor: datetime) -> AlertEmailContent:
    """Build the stalled email.

    Args:
        settings: Notifier settings.
        findings: What the log says, or None if the log could not be read.
        anchor: When the alarm changed state.

    Returns:
        The email content.
    """
    hours = settings.hours[AlertKind.STALLED]
    content = AlertEmailContent(
        summary=[STALLED_SUMMARY.format(hours=hours), STALLED_PAUSE_NOTE], section_title="CURRENT STATUS"
    )
    if findings is None:
        content.blocks = [[("Problem", DETAILS_UNAVAILABLE)]]
        return content
    not_running = findings.last_run is None or findings.last_run < anchor - COPY_NOT_RUNNING_AFTER
    if findings.last_run is None:
        no_problem = "None. The copy has not run in the last 3 days."
    elif not_running:
        no_problem = f"None. The copy has not run since {format_moment(findings.last_run)}."
    else:
        no_problem = "None found."
    problem_line, actions = _last_problem(settings, findings, no_problem)
    content.blocks = [
        [
            ("Last file copied", _moment(findings.last_saved, "None in the last 3 days")),
            ("Last time the copy ran", _moment(findings.last_run, "None in the last 3 days")),
            ("Files waiting", _count(findings.files_waiting)),
            ("Last problem", problem_line),
        ]
    ]
    content.actions = [RESTART_ACTION] if not_running else actions
    return content


def _last_problem(settings: AlertSettings, findings: AlertFindings, none_text: str) -> Tuple[str, List[str]]:
    """Describe the latest failure and what to do about it.

    Args:
        settings: Notifier settings.
        findings: What the log says.
        none_text: Text to show when nothing failed recently.

    Returns:
        A tuple of the problem line and the matching actions.
    """
    problem = findings.latest_problem
    if problem is None:
        return none_text, []
    return (
        problem_text(problem.category, problem.error, settings.landing_bucket_name),
        _unique_actions([problem.category]),
    )


def _unique_actions(categories: List[str]) -> List[str]:
    """Collect the actions for some failure categories without repeats.

    Args:
        categories: Failure categories in the order found.

    Returns:
        The distinct actions, in order. Unexpected errors have no action.
    """
    actions: List[str] = []
    for category in categories:
        action = action_text(category)
        if action and action not in actions:
            actions.append(action)
    return actions


def _count(value: Optional[int]) -> str:
    """Format a count that may be unknown.

    Args:
        value: The count, or None.

    Returns:
        The number as text, or "unknown".
    """
    return str(value) if value is not None else UNKNOWN


def _moment(value: Optional[datetime], missing_text: str) -> str:
    """Format a time that may be missing.

    Args:
        value: The time, or None.
        missing_text: Text to show when there is no time.

    Returns:
        The Eastern time text, or the missing text.
    """
    return format_moment(value) if value is not None else missing_text
