"""Unit tests for the notifier function."""

import json
import os
import unittest
from unittest import mock

from loader import load_handler

notifier = load_handler("notifier")

ALARM = {"AlarmName": "its-fw2-management-unreachable", "NewStateValue": "ALARM", "OldStateValue": "OK",
         "AlarmDescription": "FW2 is down. Restart it.", "NewStateReason": "Threshold crossed",
         "StateChangeTime": "2026-11-27T15:00:00.000+0000", "AWSAccountId": "890884507059",
         "Region": "US GovCloud (US-West)"}


def sns_event(message):
    """Wrap a message in an SNS Lambda event.

    Args:
        message: Object to serialize as the SNS message.

    Returns:
        An event dictionary with one record.
    """
    return {"Records": [{"Sns": {"Message": json.dumps(message)}}]}


class NotifierTests(unittest.TestCase):
    """Tests for parsing, formatting, and sending."""

    def test_parse_alarm_rejects_other_messages(self):
        """A non-alarm SNS message raises ValueError."""
        with self.assertRaises(ValueError):
            notifier.parse_alarm(sns_event({"hello": "world"})["Records"][0])

    def test_build_email_alarm(self):
        """Subject carries state and name. Both bodies carry the summary and no runbook section."""
        subject, text_body, html_body = notifier.build_email(ALARM)
        self.assertEqual(subject, "[ALARM] its-fw2-management-unreachable")
        self.assertIn("FW2 is down. Restart it.", text_body)
        self.assertIn("FW2 is down. Restart it.", html_body)
        self.assertNotIn("RUNBOOK", text_body)
        self.assertNotIn("RUNBOOK", html_body)

    def test_build_email_ok_state(self):
        """An OK transition is labeled OK and replaces the failure description with a recovery line."""
        subject, text_body, _ = notifier.build_email({**ALARM, "NewStateValue": "OK"})
        self.assertTrue(subject.startswith("[OK]"))
        self.assertIn(notifier.OK_SUMMARY, text_body)
        self.assertNotIn("FW2 is down", text_body)

    def test_build_email_strips_newlines_from_subject(self):
        """Newlines in the alarm name cannot break the subject header."""
        subject, _, _ = notifier.build_email({**ALARM, "AlarmName": "a\nb"})
        self.assertNotIn("\n", subject)

    def test_actions_get_their_own_bold_line(self):
        """Each **action** is its own paragraph in HTML and its own line in the plain text, with no asterisks."""
        alarm = {**ALARM, "AlarmDescription": "FW2 is down. **Restart FW2 from EC2.** Idle is normal at night."}
        _, text_body, html_body = notifier.build_email(alarm)
        self.assertIn('<p style="margin:0 0 12px 0;"><strong>Restart FW2 from EC2.</strong></p>', html_body)
        self.assertIn('<p style="margin:0 0 12px 0;">FW2 is down.</p>', html_body)
        self.assertIn("FW2 is down.\n\nRestart FW2 from EC2.\n\nIdle is normal at night.", text_body)
        self.assertNotIn("**", text_body)

    def test_split_summary_drops_blank_pieces(self):
        """Back-to-back actions and a leading action produce no empty blocks."""
        self.assertEqual(notifier.split_summary("**One.** **Two.**"), [("One.", True), ("Two.", True)])

    def test_html_escapes_alarm_text(self):
        """Markup in the description or name cannot inject HTML."""
        alarm = {**ALARM, "AlarmName": "<b>x</b>", "AlarmDescription": "<script>alert(1)</script>"}
        _, _, html_body = notifier.build_email(alarm)
        self.assertNotIn("<script>", html_body)
        self.assertNotIn("<b>x</b>", html_body)

    def test_missing_description_uses_fallback(self):
        """An alarm with no description still produces a summary."""
        alarm = {key: value for key, value in ALARM.items() if key != "AlarmDescription"}
        _, text_body, _ = notifier.build_email(alarm)
        self.assertIn("No description was set on this alarm.", text_body)

    def test_time_is_shown_in_eastern(self):
        """A UTC state change time is converted to Eastern for display."""
        self.assertEqual(notifier.format_time("2026-11-27T15:00:00.000+0000"), "Nov 27, 2026, 10:00 AM EST")

    def test_time_switches_at_daylight_saving_boundaries(self):
        """Eastern is EST before the March change and EDT after it, and back in November."""
        self.assertEqual(notifier.format_time("2026-03-08T06:59:00.000+0000"), "Mar 8, 2026, 1:59 AM EST")
        self.assertEqual(notifier.format_time("2026-03-08T07:00:00.000+0000"), "Mar 8, 2026, 3:00 AM EDT")
        self.assertEqual(notifier.format_time("2026-11-01T05:59:00.000+0000"), "Nov 1, 2026, 1:59 AM EDT")
        self.assertEqual(notifier.format_time("2026-11-01T06:00:00.000+0000"), "Nov 1, 2026, 1:00 AM EST")
        self.assertEqual(notifier.format_time("2026-07-04T16:30:00.000+0000"), "Jul 4, 2026, 12:30 PM EDT")

    def test_unparseable_or_missing_time_does_not_fail(self):
        """A bad time is shown as received and a missing time as unknown."""
        self.assertEqual(notifier.format_time("yesterday"), "yesterday")
        self.assertEqual(notifier.format_time(None), "unknown")

    def test_send_email_includes_text_and_html(self):
        """The SES call carries both body types."""
        ses = mock.Mock()
        ses.send_email.return_value = {"MessageId": "abc"}
        notifier.send_email(ses, "a@x", ["b@x"], "s", "plain", "<p>rich</p>")
        body = ses.send_email.call_args.kwargs["Content"]["Simple"]["Body"]
        self.assertEqual(body["Text"]["Data"], "plain")
        self.assertEqual(body["Html"]["Data"], "<p>rich</p>")

    def _env(self):
        """Return the environment variables the handler needs."""
        return {"ALERT_FROM": "aws@arl.psu.edu", "ALERT_TO": "a@arl.psu.edu, b@arl.psu.edu"}

    def test_handler_sends_to_all_recipients(self):
        """The handler calls SES once with every recipient."""
        ses = mock.Mock()
        ses.send_email.return_value = {"MessageId": "abc"}
        with mock.patch.dict(os.environ, self._env()), mock.patch.object(notifier.boto3, "client", return_value=ses):
            notifier.handler(sns_event(ALARM), None)
        sent = ses.send_email.call_args.kwargs
        self.assertEqual(sent["Destination"]["ToAddresses"], ["a@arl.psu.edu", "b@arl.psu.edu"])

    def test_handler_raises_on_ses_failure(self):
        """An SES error propagates so Lambda retries."""
        ses = mock.Mock()
        ses.send_email.side_effect = RuntimeError("MessageRejected")
        with mock.patch.dict(os.environ, self._env()), mock.patch.object(notifier.boto3, "client", return_value=ses):
            with self.assertRaises(RuntimeError):
                notifier.handler(sns_event(ALARM), None)


if __name__ == "__main__":
    unittest.main()
