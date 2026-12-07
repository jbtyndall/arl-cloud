"""Unit tests for the egress canary function."""

import io
import socket
import threading
import unittest
from contextlib import redirect_stdout
from unittest import mock

from loader import load_handler

canary = load_handler("egress_canary")


class ParseTargetsTests(unittest.TestCase):
    """Tests for parse_targets."""

    def test_parses_two_targets(self):
        """Two name=host pairs become two targets."""
        targets = canary.parse_targets("aws-sts=sts.example.com, login=login.example.com")
        self.assertEqual(targets, [{"name": "aws-sts", "host": "sts.example.com"},
                                   {"name": "login", "host": "login.example.com"}])

    def test_rejects_entry_without_host(self):
        """An entry with no host is a configuration error."""
        with self.assertRaises(ValueError):
            canary.parse_targets("aws-sts=")

    def test_rejects_empty_text(self):
        """No targets at all is a configuration error."""
        with self.assertRaises(ValueError):
            canary.parse_targets(" , ")


class CheckTcpTests(unittest.TestCase):
    """Tests for check_tcp using a local listener."""

    def setUp(self):
        """Start a throwaway TCP listener on a free local port."""
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(5)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def tearDown(self):
        """Close the listener."""
        self.listener.close()

    def _accept_loop(self):
        """Accept and immediately close connections until the listener is closed."""
        while True:
            try:
                connection, _ = self.listener.accept()
                connection.close()
            except OSError:
                return

    def test_open_port_is_reachable(self):
        """An open port reports reachable."""
        self.assertTrue(canary.check_tcp("127.0.0.1", self.port, 2)["reachable"])

    def test_closed_port_is_not_reachable(self):
        """A closed port reports not reachable with the error in the detail."""
        self.listener.close()
        outcome = canary.check_tcp("127.0.0.1", self.port, 2)
        self.assertFalse(outcome["reachable"])
        self.assertIn("Error", outcome["detail"])


class SummarizeTests(unittest.TestCase):
    """Tests for summarize."""

    def test_one_target_answering_is_enough(self):
        """The path works when at least one target answered."""
        summary = canary.summarize([{"reachable": False}, {"reachable": True}])
        self.assertEqual(summary, {"any_reachable": True, "reachable": 1, "total": 2})

    def test_all_targets_failing_is_a_failure(self):
        """The path is down only when every target failed."""
        summary = canary.summarize([{"reachable": False}, {"reachable": False}])
        self.assertFalse(summary["any_reachable"])


class HandlerTests(unittest.TestCase):
    """Tests for the Lambda entry point."""

    def run_handler(self, outcomes):
        """Run the handler with check_tcp mocked and return the summary and the log output.

        Args:
            outcomes: List of check_tcp results, one per target.

        Returns:
            A tuple of the summary dictionary and the captured log text.
        """
        environment = {"TARGETS": "aws-sts=sts.example.com,login=login.example.com"}
        buffer = io.StringIO()
        with mock.patch.dict("os.environ", environment), \
                mock.patch.object(canary, "check_tcp", side_effect=outcomes), \
                redirect_stdout(buffer):
            summary = canary.handler({}, None)
        return summary, buffer.getvalue()

    def test_logs_any_reachable_true_when_one_target_answers(self):
        """One answer produces AnyReachable=True, which the metric filter counts as 1."""
        failed = {"reachable": False, "detail": "TimeoutError: timed out", "elapsed_ms": 5000}
        worked = {"reachable": True, "detail": "connected", "elapsed_ms": 40}
        summary, text = self.run_handler([failed, worked])
        self.assertTrue(summary["any_reachable"])
        self.assertIn("AnyReachable=True Reachable=1 Total=2", text)
        self.assertNotIn("AnyReachable=False", text)

    def test_logs_any_reachable_false_when_all_fail(self):
        """No answers produce AnyReachable=False at ERROR level, which the metric filter counts as 0."""
        failed = {"reachable": False, "detail": "TimeoutError: timed out", "elapsed_ms": 5000}
        summary, text = self.run_handler([failed, failed])
        self.assertFalse(summary["any_reachable"])
        self.assertIn("[ERROR]", text)
        self.assertIn("AnyReachable=False Reachable=0 Total=2", text)

    def test_per_target_lines_never_contain_the_summary_marker(self):
        """Only the summary line may contain AnyReachable, or the metric would double count."""
        failed = {"reachable": False, "detail": "TimeoutError: timed out", "elapsed_ms": 5000}
        _, text = self.run_handler([failed, failed])
        lines_with_marker = [line for line in text.splitlines() if "AnyReachable" in line]
        self.assertEqual(len(lines_with_marker), 1)


if __name__ == "__main__":
    unittest.main()
