"""Tests for the alert notifier: reading the log, choosing the words, and laying out the email."""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "notifier"))

from alert_content_builder import build_content  # noqa: E402
from alert_email_renderer import build_subject, render_email  # noqa: E402
from alert_findings import AlertFindings  # noqa: E402
from alert_kind import AlertKind  # noqa: E402
from alert_log_reader import AlertLogReader  # noqa: E402
from alert_notification import AlertNotification  # noqa: E402
from alert_problem import AlertProblem  # noqa: E402
from alert_settings import AlertSettings  # noqa: E402

ANCHOR = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)


def settings() -> AlertSettings:
    """Build settings like the template's defaults.

    Returns:
        The settings.
    """
    return AlertSettings(
        sender="alerts@aws.arl.psu.edu",
        recipients=["jbt8@arl.psu.edu"],
        subject_prefix="LIONS",
        subjects={
            AlertKind.FAILURE: "A file could not be copied",
            AlertKind.OLD_MESSAGES: "Files are waiting too long to be copied",
            AlertKind.STALLED: "No files have been copied for {hours} hours",
        },
        alarm_names={
            AlertKind.FAILURE: "q-failures",
            AlertKind.OLD_MESSAGES: "q-old-messages",
            AlertKind.STALLED: "q-stalled",
        },
        hours={AlertKind.OLD_MESSAGES: 120, AlertKind.STALLED: 6},
        ses_sender_role_arn="arn:aws-us-gov:iam::1:role/ARL-SES-Sender-Alerts",
        ses_identity_arn="arn:aws-us-gov:ses:us-gov-west-1:2:identity/aws.arl.psu.edu",
        consumer_log_group="/aws/lambda/q-consumer",
        landing_bucket_name="nimbus-landing",
    )


def event(minutes_before_anchor: float, message: str) -> dict:
    """Build a fake log event.

    Args:
        minutes_before_anchor: How long before the alarm the line was logged.
        message: The log line.

    Returns:
        An event dictionary like FilterLogEvents returns.
    """
    moment = ANCHOR - timedelta(minutes=minutes_before_anchor)
    return {"timestamp": int(moment.timestamp() * 1000), "message": message}


def log_line(level: str, fields: dict) -> str:
    """Build a log line the way Lambda writes it: a prefix, then the JSON the consumer logged.

    Args:
        level: Log level name.
        fields: The JSON fields.

    Returns:
        The log line.
    """
    return f"[{level}]\t2026\tid\t{json.dumps(fields, separators=(',', ':'))}\n"


def failed_line(key, category="key_rejected", receive_count=1, version="v1", error="ClientError: x") -> str:
    """Build a copy_failed log line like the consumer writes.

    Args:
        key: File name.
        category: Failure category.
        receive_count: Attempt number.
        version: Version ID.
        error: Error text.

    Returns:
        The log line.
    """
    return log_line(
        "ERROR",
        {
            "action": "copy_failed",
            "message_id": "m",
            "receive_count": receive_count,
            "category": category,
            "error": error,
            "key": key,
            "version": version,
        },
    )


def reader_for(events) -> AlertLogReader:
    """Create a reader over fake events.

    Args:
        events: The events the fake log returns.

    Returns:
        The reader.
    """
    logs = MagicMock()
    logs.filter_log_events.return_value = {"events": events}
    return AlertLogReader(logs, "/aws/lambda/q-consumer")


class LogReaderTests(unittest.TestCase):
    """What the reader pulls out of the log."""

    def test_lists_a_file_once_with_first_failure_and_attempt_count(self):
        reader = reader_for(
            [
                event(20, failed_line("a.zip", receive_count=1)),
                event(10, failed_line("a.zip", receive_count=2)),
            ]
        )
        findings = reader.read(ANCHOR, ANCHOR)
        self.assertEqual(len(findings.failed_files), 1)
        self.assertEqual(findings.failed_files[0].attempt, 2)
        self.assertEqual(findings.failed_files[0].first_failed, ANCHOR - timedelta(minutes=20))

    def test_a_file_saved_after_its_last_failure_is_not_listed(self):
        saved = log_line("INFO", {"action": "create", "key": "a.zip", "version": "v1", "bytes": 5, "landing_bucket": "b"})
        reader = reader_for([event(10, failed_line("a.zip")), event(5, saved)])
        self.assertEqual(reader.read(ANCHOR, ANCHOR).failed_files, [])

    def test_an_old_failure_is_not_listed_but_is_not_lost_as_the_last_problem_window(self):
        reader = reader_for([event(180, failed_line("a.zip"))])
        findings = reader.read(ANCHOR, ANCHOR)
        self.assertEqual(findings.failed_files, [])
        self.assertIsNone(findings.latest_problem)

    def test_run_failure_without_a_file_becomes_the_latest_problem(self):
        failure = log_line(
            "ERROR", {"action": "run_failed", "category": "partner_unreachable", "error": "ConnectTimeoutError: x"}
        )
        reader = reader_for([event(3, failure)])
        findings = reader.read(ANCHOR, ANCHOR)
        self.assertEqual(findings.failed_files, [])
        self.assertEqual(findings.latest_problem.category, "partner_unreachable")

    def test_reads_last_run_queue_depth_last_saved_and_message_age(self):
        saved = log_line("INFO", {"action": "create", "key": "a b.zip", "version": None, "bytes": 5, "landing_bucket": "b"})
        started = log_line("INFO", {"action": "run_start", "queue_depth": 7})
        metrics = json.dumps({"_aws": {}, "MessageAgeSecondsMax": 7200, "QueueDepth": 7})
        reader = reader_for([event(50, saved), event(6, started), event(5, metrics)])
        findings = reader.read(ANCHOR, ANCHOR)
        self.assertEqual(findings.files_waiting, 7)
        self.assertEqual(findings.last_run, ANCHOR - timedelta(minutes=6))
        self.assertEqual(findings.last_saved, ANCHOR - timedelta(minutes=50))
        self.assertAlmostEqual(findings.oldest_waiting_hours, 2.0)

    def test_file_names_with_spaces_and_missing_versions_are_handled(self):
        reader = reader_for([event(5, failed_line("my file.zip", version=None))])
        failed = reader.read(ANCHOR, ANCHOR).failed_files[0]
        self.assertEqual(failed.key, "my file.zip")
        self.assertIsNone(failed.version)


class EmailTests(unittest.TestCase):
    """The words and layout."""

    def test_subject_has_state_prefix_and_text_with_no_period(self):
        self.assertEqual(
            build_subject(settings(), AlertKind.FAILURE, "ALARM"), "[ALARM] LIONS: A file could not be copied"
        )
        self.assertEqual(
            build_subject(settings(), AlertKind.STALLED, "OK"), "[OK] LIONS: No files have been copied for 6 hours"
        )

    def test_failure_email_lists_the_file_problem_and_matching_action_only(self):
        reader = reader_for([event(5, failed_line("a.zip", receive_count=3))])
        content = build_content(AlertKind.FAILURE, False, settings(), reader.read(ANCHOR, ANCHOR), ANCHOR)
        self.assertEqual(content.section_title, "FILES THAT FAILED")
        self.assertEqual(content.actions, ["Ask the LIONS contact for a new access key."])
        rows = dict(content.blocks[0])
        self.assertEqual(rows["File"], "a.zip (version v1)")
        self.assertEqual(rows["Attempt"], "3 (LIONS gives up on a file after 5 attempts)")

    def test_landing_problem_names_the_bucket_and_unexpected_error_has_no_action(self):
        landing = build_content(
            AlertKind.FAILURE,
            False,
            settings(),
            AlertFindings(latest_problem=AlertProblem("landing_denied", "x", ANCHOR)),
            ANCHOR,
        )
        self.assertIn("nimbus-landing", dict(landing.blocks[0])["Problem"])
        self.assertEqual(landing.actions, ["Check the landing bucket permissions."])
        other = build_content(
            AlertKind.FAILURE,
            False,
            settings(),
            AlertFindings(latest_problem=AlertProblem("other", "KeyError: 'x'", ANCHOR)),
            ANCHOR,
        )
        self.assertEqual(dict(other.blocks[0])["Problem"], "Unexpected error: KeyError: 'x'")
        self.assertEqual(other.actions, [])

    def test_more_than_ten_files_are_summarized(self):
        lines = [event(5, failed_line(f"f{i}.zip")) for i in range(13)]
        content = build_content(AlertKind.FAILURE, False, settings(), reader_for(lines).read(ANCHOR, ANCHOR), ANCHOR)
        self.assertEqual(len(content.blocks), 10)
        self.assertEqual(content.note, "and 3 more")

    def test_stalled_with_no_runs_says_so_and_tells_them_to_turn_the_schedule_on(self):
        content = build_content(AlertKind.STALLED, False, settings(), AlertFindings(), ANCHOR)
        self.assertEqual(content.actions, ["Turn the copy schedule back on."])
        self.assertIn("has not run", dict(content.blocks[0])["Last problem"])

    def test_old_messages_without_a_problem_says_copy_is_behind(self):
        findings = AlertFindings(last_run=ANCHOR, files_waiting=4, oldest_waiting_hours=121.5)
        content = build_content(AlertKind.OLD_MESSAGES, False, settings(), findings, ANCHOR)
        rows = dict(content.blocks[0])
        self.assertEqual(rows["Oldest file waiting"], "121.5 hours")
        self.assertTrue(rows["Last problem"].startswith("None."))
        self.assertEqual(content.actions, [])

    def test_unreadable_log_still_produces_an_email(self):
        content = build_content(AlertKind.FAILURE, False, settings(), None, ANCHOR)
        self.assertEqual(dict(content.blocks[0])["Problem"], "Details could not be retrieved.")

    def test_recovery_is_back_to_normal_with_no_details(self):
        content = build_content(AlertKind.FAILURE, True, settings(), None, ANCHOR)
        self.assertEqual(content.summary, ["Back to normal."])
        self.assertEqual(content.section_title, "")

    def test_render_escapes_html_and_has_no_display_name_artifacts(self):
        findings = AlertFindings(latest_problem=AlertProblem("other", "<script>x</script>", ANCHOR))
        content = build_content(AlertKind.FAILURE, False, settings(), findings, ANCHOR)
        subject = build_subject(settings(), AlertKind.FAILURE, "ALARM")
        text, markup = render_email(subject, "ALARM", "OK -> ALARM", "Dec 22, 2026, 1:00 PM EST", "Account 1, r", content)
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("Unexpected error: <script>x</script>", text)
        self.assertIn("Replies are not monitored.", text)


class NotificationTests(unittest.TestCase):
    """Reading alarms from SNS."""

    def test_parses_an_alarm_and_rejects_other_messages(self):
        good = {"Sns": {"Message": json.dumps({"AlarmName": "q-failures", "NewStateValue": "ALARM"})}}
        self.assertEqual(AlertNotification.from_sns_record(good).alarm_name, "q-failures")
        with self.assertRaises(ValueError):
            AlertNotification.from_sns_record({"Sns": {"Message": "{}"}})

    def test_settings_map_alarm_names_to_kinds(self):
        self.assertIs(settings().kind_for_alarm("q-stalled"), AlertKind.STALLED)
        self.assertIsNone(settings().kind_for_alarm("other"))


if __name__ == "__main__":
    unittest.main()
