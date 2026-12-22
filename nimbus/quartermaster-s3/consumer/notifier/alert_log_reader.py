"""Reads the copy's log to find out what is wrong, so the email can say it instead of sending people to look."""

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from alert_failed_file import AlertFailedFile
from alert_findings import AlertFindings
from alert_problem import AlertProblem

LOOKBACK = timedelta(days=3)
FAILED_FILE_WINDOW = timedelta(minutes=30)
LATEST_PROBLEM_WINDOW = timedelta(hours=2)
MAX_PAGES = 20
FILTER_PATTERN = '?"action=copy_failed" ?"action=run_failed" ?"action=create" ?"action=run_start" ?"MessageAgeSecondsMax"'
ACTION_PATTERN = re.compile(r"action=(\w+)")
FAILURE_PATTERN = re.compile(r"failure=(\{.*\})\s*$")
RECEIVE_COUNT_PATTERN = re.compile(r"receive_count=(\d+)")
QUEUE_DEPTH_PATTERN = re.compile(r"queue_depth=(\d+)")
CREATE_PATTERN = re.compile(r"action=create key=(?P<key>.*?) version=(?P<version>\S+) bytes=")
SECONDS_PER_HOUR = 3600


class AlertLogReader:
    """Pulls recent facts out of the consumer's log group."""

    def __init__(self, logs_client, log_group: str):
        """Create a reader.

        Args:
            logs_client: A boto3 CloudWatch Logs client.
            log_group: Name of the consumer's log group.
        """
        self._logs = logs_client
        self._log_group = log_group

    def read(self, anchor: datetime, now: datetime) -> AlertFindings:
        """Collect the findings for an alarm.

        Args:
            anchor: When the alarm changed state. Failures are judged relative to this time.
            now: The current time. The search ends here.

        Returns:
            The findings.

        Raises:
            ClientError: If the log group cannot be read.
        """
        events = self._events(anchor - LOOKBACK, now)
        failures: List[Tuple[datetime, dict, str]] = []
        created: Dict[Tuple[str, str], datetime] = {}
        run_starts: List[Tuple[datetime, str]] = []
        oldest_age_seconds: Optional[float] = None
        newest_age_time: Optional[datetime] = None

        for moment, message in events:
            action = ACTION_PATTERN.search(message)
            name = action.group(1) if action else None
            if name in ("copy_failed", "run_failed"):
                failures.append((moment, self._failure_fields(message), message))
            elif name == "create":
                match = CREATE_PATTERN.search(message)
                if match:
                    created[(match["key"], match["version"])] = moment
            elif name == "run_start":
                run_starts.append((moment, message))
            elif message.lstrip().startswith("{") and "MessageAgeSecondsMax" in message:
                age = self._emf_age(message)
                if age is not None and (newest_age_time is None or moment >= newest_age_time):
                    oldest_age_seconds, newest_age_time = age, moment

        findings = AlertFindings()
        findings.failed_files = self._failed_files(failures, created, anchor)
        findings.latest_problem = self._latest_problem(failures, anchor)
        findings.last_saved = max(created.values()) if created else None
        if run_starts:
            last_start, last_message = max(run_starts, key=lambda item: item[0])
            findings.last_run = last_start
            depth = QUEUE_DEPTH_PATTERN.search(last_message)
            findings.files_waiting = int(depth.group(1)) if depth else None
        if oldest_age_seconds is not None:
            findings.oldest_waiting_hours = oldest_age_seconds / SECONDS_PER_HOUR
        return findings

    def _events(self, start: datetime, end: datetime) -> List[Tuple[datetime, str]]:
        """Fetch the matching log events, oldest first.

        Args:
            start: Search start.
            end: Search end.

        Returns:
            A list of (time, message) pairs.
        """
        events: List[Tuple[datetime, str]] = []
        arguments = {
            "logGroupName": self._log_group,
            "startTime": int(start.timestamp() * 1000),
            "endTime": int(end.timestamp() * 1000),
            "filterPattern": FILTER_PATTERN,
        }
        for _ in range(MAX_PAGES):
            response = self._logs.filter_log_events(**arguments)
            for event in response.get("events", []):
                events.append((datetime.fromtimestamp(event["timestamp"] / 1000, tz=timezone.utc), event["message"]))
            token = response.get("nextToken")
            if not token:
                break
            arguments["nextToken"] = token
        return events

    @staticmethod
    def _failure_fields(message: str) -> dict:
        """Read the failure details from a failure log line.

        Args:
            message: The log line.

        Returns:
            The decoded fields, with the receive count added. Empty fields if the line has no details.
        """
        fields: dict = {}
        match = FAILURE_PATTERN.search(message)
        if match:
            try:
                fields = json.loads(match.group(1))
            except ValueError:
                fields = {}
        count = RECEIVE_COUNT_PATTERN.search(message)
        if count:
            fields["receive_count"] = int(count.group(1))
        return fields

    @staticmethod
    def _emf_age(message: str) -> Optional[float]:
        """Read the oldest message age from a metrics line.

        Args:
            message: The log line, a JSON object.

        Returns:
            The age in seconds, or None if the line is not valid.
        """
        try:
            value = json.loads(message)["MessageAgeSecondsMax"]
            return float(value)
        except (ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def _failed_files(
        failures: List[Tuple[datetime, dict, str]], created: Dict[Tuple[str, str], datetime], anchor: datetime
    ) -> List[AlertFailedFile]:
        """Work out which files are still failing.

        A file counts if it failed within the last 30 minutes before the alarm and was not saved afterward.

        Args:
            failures: Failure events as (time, fields, message).
            created: When each (key, version) was last saved.
            anchor: When the alarm changed state.

        Returns:
            The still-failing files, oldest first failure first.
        """
        grouped: Dict[Tuple[str, str], List[Tuple[datetime, dict]]] = {}
        for moment, fields, _ in failures:
            if fields.get("key"):
                grouped.setdefault((fields["key"], str(fields.get("version"))), []).append((moment, fields))
        files = []
        for (key, version), attempts in grouped.items():
            attempts.sort(key=lambda item: item[0])
            last_moment, last_fields = attempts[-1]
            if last_moment < anchor - FAILED_FILE_WINDOW:
                continue
            saved_at = created.get((key, version))
            if saved_at is not None and saved_at > last_moment:
                continue
            files.append(
                AlertFailedFile(
                    key=key,
                    version=None if version == "None" else version,
                    category=last_fields.get("category", "other"),
                    error=last_fields.get("error", ""),
                    attempt=max([fields.get("receive_count", 0) for _, fields in attempts] + [len(attempts)]),
                    first_failed=attempts[0][0],
                    last_failed=last_moment,
                )
            )
        return sorted(files, key=lambda item: item.first_failed)

    @staticmethod
    def _latest_problem(failures: List[Tuple[datetime, dict, str]], anchor: datetime) -> Optional[AlertProblem]:
        """Find the most recent failure of any kind in the last two hours before the alarm.

        Args:
            failures: Failure events as (time, fields, message).
            anchor: When the alarm changed state.

        Returns:
            The failure, or None if nothing failed recently.
        """
        recent = [item for item in failures if item[0] >= anchor - LATEST_PROBLEM_WINDOW and item[1].get("category")]
        if not recent:
            return None
        moment, fields, _ = max(recent, key=lambda item: item[0])
        return AlertProblem(category=fields["category"], error=fields.get("error", ""), occurred_at=moment)
