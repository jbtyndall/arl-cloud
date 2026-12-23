from datetime import datetime
from typing import List, Optional, Tuple

from alert_models import AlarmKind, EmailContent, FailedFile, LogReport
from alert_settings import AlertSettings
from alert_time import format_moment

CATEGORY_SOURCE_KEY_REJECTED = "source_key_rejected"
CATEGORY_SOURCE_UNREACHABLE = "source_unreachable"
CATEGORY_DESTINATION_DENIED = "destination_denied"
CATEGORY_SOURCE_FILE_MISSING = "source_file_missing"
SOURCE_MESSAGE_KEEP_DAYS = 14

RECOVERY_SUMMARY = "Back to normal."
FILE_NOT_SAVED_SUMMARY = "A file from LIONS could not be saved."
FAILURE_SUMMARY = f"{FILE_NOT_SAVED_SUMMARY} The transfer tries again on its own."
TRIES_TEXT = "{attempts}. The transfer stops trying {days} days after LIONS first sent the file."
OLD_MESSAGES_SUMMARY = (
    "A file from LIONS has waited {hours} hours to be saved. LIONS deletes old files after {retention_days} days, "
    "so a file that waits too long can be lost."
)
STALLED_SUMMARY = (
    "No file from LIONS has been saved for {hours} hours, and files are waiting. "
    "Saving has either failed or stopped."
)
STALLED_PAUSE_NOTE = "Ignore this message if someone paused the transfer on purpose."
DETAILS_UNAVAILABLE_TEXT = "The details could not be looked up."
NO_DETAILS_TEXT = "No details were found for this problem."
FALLING_BEHIND_TEXT = "None. Files are being saved, but not fast enough to catch up."
NO_PROBLEM_TEXT = "None found."
RESTART_ACTION = "Turn the transfer schedule back on."
UNKNOWN_TEXT = "unknown"

SOURCE_KEY_REJECTED_TEXT = "LIONS rejected the LIONS key. LIONS may have replaced it or deleted it."
SOURCE_UNREACHABLE_TEXT = "The connection to LIONS failed. A network or firewall problem may be blocking it."
DESTINATION_DENIED_TEXT = "The file could not be saved in the bucket {bucket}. Permission was denied."
SOURCE_FILE_MISSING_TEXT = "LIONS no longer has this file. It cannot be copied."
UNEXPECTED_ERROR_TEXT = "Something unexpected went wrong: {error}"

SOURCE_KEY_REJECTED_ACTION = "Ask LIONS for a new key."
SOURCE_UNREACHABLE_ACTION = "Ask NETM to check the firewall."
DESTINATION_DENIED_ACTION = "Check the permissions on the bucket."
SOURCE_FILE_MISSING_ACTION = "Ask LIONS to send this file again."

FAILED_FILES_TITLE = "FILES THAT FAILED"
PROBLEM_TITLE = "PROBLEM"
CURRENT_STATUS_TITLE = "CURRENT STATUS"


def build_content(
    alarm_kind: AlarmKind,
    is_recovery: bool,
    settings: AlertSettings,
    report: Optional[LogReport],
    alarm_changed_at: datetime,
) -> EmailContent:
    if is_recovery:
        return EmailContent(summary_paragraphs=[RECOVERY_SUMMARY])
    if alarm_kind is AlarmKind.FAILURE:
        return _failure_content(settings, report)
    if alarm_kind is AlarmKind.OLD_MESSAGES:
        return _old_messages_content(settings, report)
    return _stalled_content(settings, report, alarm_changed_at)


def problem_text(category: str, error: str, destination_bucket_name: str) -> str:
    if category == CATEGORY_SOURCE_KEY_REJECTED:
        return SOURCE_KEY_REJECTED_TEXT
    if category == CATEGORY_SOURCE_UNREACHABLE:
        return SOURCE_UNREACHABLE_TEXT
    if category == CATEGORY_DESTINATION_DENIED:
        return DESTINATION_DENIED_TEXT.format(bucket=destination_bucket_name)
    if category == CATEGORY_SOURCE_FILE_MISSING:
        return SOURCE_FILE_MISSING_TEXT
    return UNEXPECTED_ERROR_TEXT.format(error=error)


def action_text(category: str) -> Optional[str]:
    if category == CATEGORY_SOURCE_KEY_REJECTED:
        return SOURCE_KEY_REJECTED_ACTION
    if category == CATEGORY_SOURCE_UNREACHABLE:
        return SOURCE_UNREACHABLE_ACTION
    if category == CATEGORY_DESTINATION_DENIED:
        return DESTINATION_DENIED_ACTION
    if category == CATEGORY_SOURCE_FILE_MISSING:
        return SOURCE_FILE_MISSING_ACTION
    return None


def _failure_content(settings: AlertSettings, report: Optional[LogReport]) -> EmailContent:
    content = EmailContent(summary_paragraphs=[_failure_summary(report)], details_title=PROBLEM_TITLE)
    if report is None:
        content.detail_groups = [[("Problem", DETAILS_UNAVAILABLE_TEXT)]]
        return content
    if report.failed_files:
        content.details_title = FAILED_FILES_TITLE
        for failed_file in report.failed_files[: settings.max_files_listed]:
            content.detail_groups.append(_failed_file_rows(settings, failed_file))
        hidden_count = len(report.failed_files) - settings.max_files_listed
        content.note = f"and {hidden_count} more" if hidden_count > 0 else ""
        content.actions = _distinct_actions([failed_file.category for failed_file in report.failed_files])
        return content
    if report.latest_problem:
        problem = report.latest_problem
        content.detail_groups = [
            [("Problem", problem_text(problem.category, problem.error, settings.destination_bucket_name))]
        ]
        content.actions = _distinct_actions([problem.category])
        return content
    content.detail_groups = [[("Problem", NO_DETAILS_TEXT)]]
    return content


def _failure_summary(report: Optional[LogReport]) -> str:
    if report is None:
        return FAILURE_SUMMARY
    categories = [failed_file.category for failed_file in report.failed_files]
    if not categories and report.latest_problem:
        categories = [report.latest_problem.category]
    if categories and all(category == CATEGORY_SOURCE_FILE_MISSING for category in categories):
        return FILE_NOT_SAVED_SUMMARY
    return FAILURE_SUMMARY


def _failed_file_rows(settings: AlertSettings, failed_file: FailedFile) -> List[Tuple[str, str]]:
    rows = [
        ("File", failed_file.key),
        ("Problem", problem_text(failed_file.category, failed_file.error, settings.destination_bucket_name)),
    ]
    if failed_file.category != CATEGORY_SOURCE_FILE_MISSING:
        rows.append(("Tries so far", TRIES_TEXT.format(attempts=failed_file.attempts, days=SOURCE_MESSAGE_KEEP_DAYS)))
    rows.append(("First failed", format_moment(failed_file.first_failed_at, settings.time_zone)))
    return rows


def _old_messages_content(settings: AlertSettings, report: Optional[LogReport]) -> EmailContent:
    summary = OLD_MESSAGES_SUMMARY.format(
        hours=settings.alarm_hours[AlarmKind.OLD_MESSAGES], retention_days=settings.source_retention_days
    )
    content = EmailContent(summary_paragraphs=[summary], details_title=CURRENT_STATUS_TITLE)
    if report is None:
        content.detail_groups = [[("Problem", DETAILS_UNAVAILABLE_TEXT)]]
        return content
    oldest_waiting = (
        f"{report.oldest_waiting_hours:.1f} hours" if report.oldest_waiting_hours is not None else UNKNOWN_TEXT
    )
    last_problem, actions = _last_problem(settings, report, FALLING_BEHIND_TEXT)
    content.detail_groups = [
        [
            ("Oldest file waiting", oldest_waiting),
            ("Files waiting", _count_text(report.files_waiting)),
            ("Last problem", last_problem),
        ]
    ]
    content.actions = actions
    return content


def _stalled_content(settings: AlertSettings, report: Optional[LogReport], alarm_changed_at: datetime) -> EmailContent:
    summary = STALLED_SUMMARY.format(hours=settings.alarm_hours[AlarmKind.STALLED])
    content = EmailContent(
        summary_paragraphs=[summary, STALLED_PAUSE_NOTE], details_title=CURRENT_STATUS_TITLE
    )
    if report is None:
        content.detail_groups = [[("Problem", DETAILS_UNAVAILABLE_TEXT)]]
        return content
    lookback_days = settings.log_lookback.days
    nothing_in_lookback = f"None in the last {lookback_days} days"
    transfer_stopped = (
        report.last_run_at is None or report.last_run_at < alarm_changed_at - settings.transfer_not_running_after
    )
    if report.last_run_at is None:
        no_problem_text = f"None. No transfer has run in the last {lookback_days} days."
    elif transfer_stopped:
        no_problem_text = (
            f"None. No transfer has run since {format_moment(report.last_run_at, settings.time_zone)}."
        )
    else:
        no_problem_text = NO_PROBLEM_TEXT
    last_problem, actions = _last_problem(settings, report, no_problem_text)
    content.detail_groups = [
        [
            ("Last file saved", _moment_text(report.last_file_saved_at, settings, nothing_in_lookback)),
            ("Last time a transfer ran", _moment_text(report.last_run_at, settings, nothing_in_lookback)),
            ("Files waiting", _count_text(report.files_waiting)),
            ("Last problem", last_problem),
        ]
    ]
    content.actions = [RESTART_ACTION] if transfer_stopped else actions
    return content


def _last_problem(settings: AlertSettings, report: LogReport, no_problem_text: str) -> Tuple[str, List[str]]:
    problem = report.latest_problem
    if problem is None:
        return no_problem_text, []
    return (
        problem_text(problem.category, problem.error, settings.destination_bucket_name),
        _distinct_actions([problem.category]),
    )


def _distinct_actions(categories: List[str]) -> List[str]:
    actions: List[str] = []
    for category in categories:
        action = action_text(category)
        if action and action not in actions:
            actions.append(action)
    return actions


def _count_text(count: Optional[int]) -> str:
    return str(count) if count is not None else UNKNOWN_TEXT


def _moment_text(moment: Optional[datetime], settings: AlertSettings, missing_text: str) -> str:
    return format_moment(moment, settings.time_zone) if moment is not None else missing_text
