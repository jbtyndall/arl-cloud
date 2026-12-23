import json
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Tuple

from alert_models import FailedFile, LoggedProblem, LogReport
from alert_settings import AlertSettings

MESSAGE_FAILED = "message_failed"
RUN_FAILED = "run_failed"
DEAD_LETTER_CHECK_FAILED = "dead_letter_check_failed"
FAILURE_MESSAGES = (MESSAGE_FAILED, RUN_FAILED, DEAD_LETTER_CHECK_FAILED)
RUN_STARTED = "run_started"
RUN_FINISHED = "run_finished"
FILE_SAVED = "file_saved"
SECONDS_PER_HOUR = 3600
MILLISECONDS_PER_SECOND = 1000

Event = Tuple[datetime, dict]
FileId = Tuple[str, Optional[str]]


def json_filter_pattern(messages: Iterable[str]) -> str:
    conditions = " || ".join(f'($.message = "{message}")' for message in messages)
    return "{ " + conditions + " }"


HISTORY_FILTER_PATTERN = json_filter_pattern([*FAILURE_MESSAGES, RUN_STARTED, RUN_FINISHED])
SAVED_FILES_FILTER_PATTERN = json_filter_pattern([FILE_SAVED])


class AlertLogReader:
    def __init__(self, logs_client, settings: AlertSettings):
        self._logs = logs_client
        self._settings = settings

    def read(self, alarm_changed_at: datetime, now: datetime) -> LogReport:
        history = self._events(alarm_changed_at - self._settings.log_lookback, now, HISTORY_FILTER_PATTERN)
        saved_recently = self._events(
            alarm_changed_at - self._settings.failed_file_window, now, SAVED_FILES_FILTER_PATTERN
        )
        failures = [event for event in history if event[1]["message"] in FAILURE_MESSAGES]
        run_starts = [event for event in history if event[1]["message"] == RUN_STARTED]
        run_finishes = [event for event in history if event[1]["message"] == RUN_FINISHED]
        saved_at = {
            (fields["key"], fields.get("version")): moment for moment, fields in saved_recently if fields.get("key")
        }

        report = LogReport()
        report.failed_files = self._failed_files(failures, saved_at, alarm_changed_at)
        report.latest_problem = self._latest_problem(failures, alarm_changed_at)
        report.last_file_saved_at = self._last_run_that_saved_files(run_finishes)
        if run_starts:
            last_start_at, last_start = max(run_starts, key=lambda event: event[0])
            report.last_run_at = last_start_at
            report.files_waiting = last_start.get("queue_depth")
        report.oldest_waiting_hours = self._oldest_waiting_hours(run_finishes)
        return report

    def _events(self, start: datetime, end: datetime, filter_pattern: str) -> List[Event]:
        pages = self._logs.get_paginator("filter_log_events").paginate(
            logGroupName=self._settings.consumer_log_group,
            startTime=int(start.timestamp() * MILLISECONDS_PER_SECOND),
            endTime=int(end.timestamp() * MILLISECONDS_PER_SECOND),
            filterPattern=filter_pattern,
        )
        return [
            (
                datetime.fromtimestamp(event["timestamp"] / MILLISECONDS_PER_SECOND, tz=timezone.utc),
                json.loads(event["message"]),
            )
            for page in pages
            for event in page.get("events", [])
        ]

    @staticmethod
    def _last_run_that_saved_files(run_finishes: List[Event]) -> Optional[datetime]:
        runs_with_saves = [moment for moment, fields in run_finishes if fields.get("files_saved")]
        return max(runs_with_saves) if runs_with_saves else None

    @staticmethod
    def _oldest_waiting_hours(run_finishes: List[Event]) -> Optional[float]:
        runs_with_age = [event for event in run_finishes if event[1].get("oldest_message_age_seconds") is not None]
        if not runs_with_age:
            return None
        _, latest = max(runs_with_age, key=lambda event: event[0])
        return latest["oldest_message_age_seconds"] / SECONDS_PER_HOUR

    def _failed_files(
        self, failures: List[Event], saved_at: Dict[FileId, datetime], alarm_changed_at: datetime
    ) -> List[FailedFile]:
        failures_by_file: Dict[FileId, List[Event]] = {}
        for moment, fields in failures:
            if fields.get("key"):
                failures_by_file.setdefault((fields["key"], fields.get("version")), []).append((moment, fields))

        failed_files = []
        for file_id, attempts in failures_by_file.items():
            attempts.sort(key=lambda event: event[0])
            last_failed_at, last_failure = attempts[-1]
            if last_failed_at < alarm_changed_at - self._settings.failed_file_window:
                continue
            file_saved_at = saved_at.get(file_id)
            if file_saved_at is not None and file_saved_at > last_failed_at:
                continue
            failed_files.append(
                FailedFile(
                    key=file_id[0],
                    category=last_failure.get("category", "other"),
                    error=last_failure.get("error", ""),
                    attempts=max([fields.get("receive_count", 0) for _, fields in attempts] + [len(attempts)]),
                    first_failed_at=attempts[0][0],
                    last_failed_at=last_failed_at,
                )
            )
        return sorted(failed_files, key=lambda failed_file: failed_file.first_failed_at)

    def _latest_problem(self, failures: List[Event], alarm_changed_at: datetime) -> Optional[LoggedProblem]:
        recent = [
            event
            for event in failures
            if event[0] >= alarm_changed_at - self._settings.latest_problem_window and event[1].get("category")
        ]
        if not recent:
            return None
        moment, fields = max(recent, key=lambda event: event[0])
        return LoggedProblem(category=fields["category"], error=fields.get("error", ""), occurred_at=moment)
