import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import sys_path_setup

from alert_content import build_content
from alert_email_renderer import build_subject, render_email
from alert_log_reader import HISTORY_FILTER_PATTERN, AlertLogReader
from alert_models import AlarmKind, AlertNotification, LoggedProblem, LogReport
from alert_time import format_moment, parse_state_change_time
from alert_fixtures import ALARM_CHANGED_AT, EASTERN, alert_settings

def log_event(minutes_before_alarm: float, fields: dict) -> dict:
    moment = ALARM_CHANGED_AT - timedelta(minutes=minutes_before_alarm)
    return {"timestamp": int(moment.timestamp() * 1000), "message": json.dumps(fields)}


def message_failed(minutes_before_alarm, key, category="source_key_rejected", receive_count=1, error="ClientError: x"):
    return log_event(
        minutes_before_alarm,
        {
            "message": "message_failed",
            "receive_count": receive_count,
            "category": category,
            "error": error,
            "key": key,
            "version": "v1",
        },
    )


def file_saved(minutes_before_alarm, key):
    return log_event(minutes_before_alarm, {"message": "file_saved", "key": key, "version": "v1"})


def reader_over(history_events, saved_events=()) -> AlertLogReader:
    logs = MagicMock()

    def paginate(**arguments):
        events = history_events if arguments["filterPattern"] == HISTORY_FILTER_PATTERN else saved_events
        return [{"events": list(events)}]

    logs.get_paginator.return_value.paginate.side_effect = paginate
    return AlertLogReader(logs, alert_settings())


def report_from(history_events, saved_events=()) -> LogReport:
    return reader_over(history_events, saved_events).read(ALARM_CHANGED_AT, ALARM_CHANGED_AT)


class LogReaderTests(unittest.TestCase):
    def test_lists_a_file_once_with_first_failure_and_attempt_count(self):
        report = report_from(
            [message_failed(20, "a.zip", receive_count=1), message_failed(10, "a.zip", receive_count=2)]
        )
        self.assertEqual(len(report.failed_files), 1)
        self.assertEqual(report.failed_files[0].attempts, 2)
        self.assertEqual(report.failed_files[0].first_failed_at, ALARM_CHANGED_AT - timedelta(minutes=20))

    def test_a_file_saved_after_its_last_failure_is_not_listed(self):
        report = report_from([message_failed(10, "a.zip")], [file_saved(5, "a.zip")])
        self.assertEqual(report.failed_files, [])

    def test_an_old_failure_is_not_listed(self):
        report = report_from([message_failed(180, "a.zip")])
        self.assertEqual(report.failed_files, [])
        self.assertIsNone(report.latest_problem)

    def test_run_failure_without_a_file_becomes_the_latest_problem(self):
        report = report_from(
            [log_event(3, {"message": "run_failed", "category": "source_unreachable", "error": "ConnectTimeoutError: x"})]
        )
        self.assertEqual(report.failed_files, [])
        self.assertEqual(report.latest_problem.category, "source_unreachable")

    def test_reads_last_run_queue_depth_last_save_and_message_age(self):
        report = report_from(
            [
                log_event(50, {"message": "run_finished", "files_saved": 4, "oldest_message_age_seconds": None}),
                log_event(6, {"message": "run_started", "queue_depth": 7}),
                log_event(5, {"message": "run_finished", "files_saved": 0, "oldest_message_age_seconds": 7200}),
            ]
        )
        self.assertEqual(report.files_waiting, 7)
        self.assertEqual(report.last_run_at, ALARM_CHANGED_AT - timedelta(minutes=6))
        self.assertEqual(report.last_file_saved_at, ALARM_CHANGED_AT - timedelta(minutes=50))
        self.assertAlmostEqual(report.oldest_waiting_hours, 2.0)

    def test_file_names_with_spaces_and_missing_versions_are_handled(self):
        event = log_event(5, {"message": "message_failed", "key": "my file.zip", "version": None, "category": "other"})
        failed_file = report_from([event]).failed_files[0]
        self.assertEqual(failed_file.key, "my file.zip")

    def test_the_filter_pattern_is_a_json_pattern_over_the_message_field(self):
        self.assertTrue(HISTORY_FILTER_PATTERN.startswith("{ ($.message = "))
        self.assertIn('"message_failed"', HISTORY_FILTER_PATTERN)


class EmailContentTests(unittest.TestCase):
    def test_subject_has_state_prefix_and_text_with_no_period(self):
        self.assertEqual(
            build_subject(alert_settings(), AlarmKind.FAILURE, "ALARM"), "[PROBLEM] LIONS: A file could not be copied"
        )
        self.assertEqual(
            build_subject(alert_settings(), AlarmKind.STALLED, "OK"),
            "[RESOLVED] LIONS: No files have been copied for 6 hours",
        )

    def test_failure_email_lists_the_file_problem_and_matching_action_only(self):
        report = report_from([message_failed(5, "a.zip", receive_count=3)])
        content = build_content(AlarmKind.FAILURE, False, alert_settings(), report, ALARM_CHANGED_AT)
        self.assertEqual(content.details_title, "FILES THAT FAILED")
        self.assertEqual(content.actions, ["Ask LIONS for a new key."])
        rows = dict(content.detail_groups[0])
        self.assertEqual(rows["File"], "a.zip")
        self.assertEqual(
            rows["Tries so far"], "3. The transfer stops trying 14 days after LIONS first sent the file."
        )

    def test_a_missing_file_email_asks_for_the_file_again_and_promises_no_retry(self):
        report = report_from([message_failed(5, "a.zip", category="source_file_missing", receive_count=6)])
        content = build_content(AlarmKind.FAILURE, False, alert_settings(), report, ALARM_CHANGED_AT)
        rows = dict(content.detail_groups[0])
        self.assertEqual(content.summary_paragraphs, ["A file from LIONS could not be saved."])
        self.assertEqual(rows["Problem"], "LIONS no longer has this file. It cannot be copied.")
        self.assertNotIn("Tries so far", rows)
        self.assertEqual(content.actions, ["Ask LIONS to send this file again."])

    def test_destination_problem_names_the_bucket_and_unexpected_error_has_no_action(self):
        denied = build_content(
            AlarmKind.FAILURE,
            False,
            alert_settings(),
            LogReport(latest_problem=LoggedProblem("destination_denied", "x", ALARM_CHANGED_AT)),
            ALARM_CHANGED_AT,
        )
        self.assertIn("nimbus-landing", dict(denied.detail_groups[0])["Problem"])
        self.assertEqual(denied.actions, ["Check the permissions on the bucket."])
        other = build_content(
            AlarmKind.FAILURE,
            False,
            alert_settings(),
            LogReport(latest_problem=LoggedProblem("other", "KeyError: 'x'", ALARM_CHANGED_AT)),
            ALARM_CHANGED_AT,
        )
        self.assertEqual(
            dict(other.detail_groups[0])["Problem"], "Something unexpected went wrong: KeyError: 'x'"
        )
        self.assertEqual(other.actions, [])

    def test_more_files_than_the_limit_are_summarized(self):
        events = [message_failed(5, f"f{index}.zip") for index in range(13)]
        content = build_content(AlarmKind.FAILURE, False, alert_settings(), report_from(events), ALARM_CHANGED_AT)
        self.assertEqual(len(content.detail_groups), 10)
        self.assertEqual(content.note, "and 3 more")

    def test_stalled_with_no_runs_says_so_and_says_to_turn_the_schedule_on(self):
        content = build_content(AlarmKind.STALLED, False, alert_settings(), LogReport(), ALARM_CHANGED_AT)
        self.assertEqual(content.actions, ["Turn the transfer schedule back on."])
        self.assertIn("No transfer has run", dict(content.detail_groups[0])["Last problem"])

    def test_old_messages_without_a_problem_says_saving_is_behind(self):
        report = LogReport(last_run_at=ALARM_CHANGED_AT, files_waiting=4, oldest_waiting_hours=121.5)
        content = build_content(AlarmKind.OLD_MESSAGES, False, alert_settings(), report, ALARM_CHANGED_AT)
        rows = dict(content.detail_groups[0])
        self.assertEqual(rows["Oldest file waiting"], "121.5 hours")
        self.assertTrue(rows["Last problem"].startswith("None."))
        self.assertEqual(content.actions, [])
        self.assertIn("7 days", content.summary_paragraphs[0])

    def test_unreadable_log_still_produces_an_email(self):
        content = build_content(AlarmKind.FAILURE, False, alert_settings(), None, ALARM_CHANGED_AT)
        self.assertEqual(dict(content.detail_groups[0])["Problem"], "The details could not be looked up.")

    def test_recovery_is_back_to_normal_with_no_details(self):
        content = build_content(AlarmKind.FAILURE, True, alert_settings(), None, ALARM_CHANGED_AT)
        self.assertEqual(content.summary_paragraphs, ["Back to normal."])
        self.assertEqual(content.details_title, "")

    def test_emails_contain_no_developer_jargon(self):
        for alarm_kind in AlarmKind:
            content = build_content(alarm_kind, False, alert_settings(), LogReport(), ALARM_CHANGED_AT)
            text, _ = render_email("[PROBLEM] LIONS: x", "ALARM", "when", "where", content)
            for jargon in ("consumer", "Lambda", "queue", "bucket policy", "version", "SQS", "S3"):
                self.assertNotIn(jargon, text, f"{jargon} in {alarm_kind}")


class EmailRenderingTests(unittest.TestCase):
    def test_html_is_escaped_and_text_is_not(self):
        report = LogReport(latest_problem=LoggedProblem("other", "<script>x</script>", ALARM_CHANGED_AT))
        content = build_content(AlarmKind.FAILURE, False, alert_settings(), report, ALARM_CHANGED_AT)
        subject = build_subject(alert_settings(), AlarmKind.FAILURE, "ALARM")
        text, markup = render_email(subject, "ALARM", "Dec 22, 2026, 1:00 PM EST", "Account 1, r", content)
        self.assertNotIn("<script>", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("Something unexpected went wrong: <script>x</script>", text)
        self.assertIn("Replies are not read.", text)

    def test_every_detail_row_appears_in_both_bodies(self):
        report = report_from([message_failed(5, "a.zip", receive_count=3)])
        content = build_content(AlarmKind.FAILURE, False, alert_settings(), report, ALARM_CHANGED_AT)
        text, markup = render_email("[PROBLEM] LIONS: x", "ALARM", "when", "where", content)
        for label in ("File", "Problem", "Tries so far", "First failed"):
            self.assertIn(f"{label}:", text)
            self.assertIn(f"<strong>{label}:</strong>", markup)


class NotificationTests(unittest.TestCase):
    def test_parses_an_alarm_and_rejects_other_messages(self):
        alarm = {"Sns": {"Message": json.dumps({"AlarmName": "q-failures", "NewStateValue": "ALARM"})}}
        self.assertEqual(AlertNotification.from_sns_record(alarm).alarm_name, "q-failures")
        with self.assertRaises(ValueError):
            AlertNotification.from_sns_record({"Sns": {"Message": "{}"}})

    def test_settings_map_alarm_names_to_kinds(self):
        self.assertIs(alert_settings().alarm_kind_for("q-stalled"), AlarmKind.STALLED)
        self.assertIsNone(alert_settings().alarm_kind_for("other"))


class TimeFormatTests(unittest.TestCase):
    def test_formats_winter_and_summer_in_eastern_time(self):
        self.assertEqual(
            format_moment(datetime(2026, 11, 27, 15, 0, tzinfo=timezone.utc), EASTERN), "Nov 27, 2026, 10:00 AM EST"
        )
        self.assertEqual(
            format_moment(datetime(2026, 7, 4, 16, 5, tzinfo=timezone.utc), EASTERN), "Jul 4, 2026, 12:05 PM EDT"
        )

    def test_parses_the_state_change_time_cloudwatch_sends(self):
        self.assertEqual(
            parse_state_change_time("2026-11-27T15:00:00.000+0000"), datetime(2026, 11, 27, 15, 0, tzinfo=timezone.utc)
        )
        self.assertIsNone(parse_state_change_time("not a time"))
        self.assertIsNone(parse_state_change_time(None))


if __name__ == "__main__":
    unittest.main()
