"""Tests for sorting failures into the reasons the alert email explains."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))

from botocore.exceptions import ClientError, ConnectTimeoutError, EndpointConnectionError  # noqa: E402

from consumer import Consumer  # noqa: E402
from failure_category import FailureCategory  # noqa: E402
from failure_classifier import FailureClassifier  # noqa: E402
from failure_side import FailureSide  # noqa: E402
from s3_event_parser import S3EventParser  # noqa: E402


def client_error(code: str) -> ClientError:
    """Build a ClientError with the given code.

    Args:
        code: AWS error code.

    Returns:
        The error.
    """
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "HeadObject")


def marked(error: Exception, side: FailureSide) -> Exception:
    """Mark an error with the side it came from, the way the copier does.

    Args:
        error: The error.
        side: The system it came from.

    Returns:
        The same error, marked.
    """
    try:
        with FailureClassifier.side(side):
            raise error
    except Exception as raised:
        return raised


class FailureClassifierTests(unittest.TestCase):
    """How errors are sorted."""

    def test_rejected_partner_key_is_key_rejected(self):
        for code in ("InvalidAccessKeyId", "SignatureDoesNotMatch", "InvalidClientTokenId", "403"):
            error = marked(client_error(code), FailureSide.SOURCE)
            self.assertEqual(FailureClassifier.classify(error), FailureCategory.KEY_REJECTED, code)

    def test_unmarked_access_denied_from_the_queue_is_key_rejected(self):
        self.assertEqual(FailureClassifier.classify(client_error("AccessDenied")), FailureCategory.KEY_REJECTED)

    def test_access_denied_on_the_landing_bucket_is_landing_denied(self):
        error = marked(client_error("AccessDenied"), FailureSide.LANDING)
        self.assertEqual(FailureClassifier.classify(error), FailureCategory.LANDING_DENIED)

    def test_wrapped_upload_access_denied_is_landing_denied(self):
        error = marked(
            RuntimeError("Failed to upload x: An error occurred (AccessDenied) when calling the PutObject operation"),
            FailureSide.LANDING,
        )
        self.assertEqual(FailureClassifier.classify(error), FailureCategory.LANDING_DENIED)

    def test_network_errors_are_partner_unreachable(self):
        for error in (ConnectTimeoutError(endpoint_url="https://x"), EndpointConnectionError(endpoint_url="https://x")):
            self.assertEqual(FailureClassifier.classify(error), FailureCategory.PARTNER_UNREACHABLE)

    def test_network_error_on_the_landing_side_is_other(self):
        error = marked(ConnectTimeoutError(endpoint_url="https://x"), FailureSide.LANDING)
        self.assertEqual(FailureClassifier.classify(error), FailureCategory.OTHER)

    def test_secret_problems_are_other_even_if_access_denied(self):
        error = marked(client_error("AccessDeniedException"), FailureSide.SECRETS)
        self.assertEqual(FailureClassifier.classify(error), FailureCategory.OTHER)

    def test_anything_else_is_other(self):
        self.assertEqual(FailureClassifier.classify(ValueError("boom")), FailureCategory.OTHER)

    def test_side_marker_keeps_the_original_exception_type(self):
        with self.assertRaises(ClientError):
            with FailureClassifier.side(FailureSide.SOURCE):
                raise client_error("403")

    def test_log_fields_cap_the_error_text(self):
        fields = FailureClassifier.to_log_fields(ValueError("x" * 2000))
        self.assertEqual(fields["category"], "other")
        self.assertLessEqual(len(fields["error"]), 500)


class CopyFailedLogTests(unittest.TestCase):
    """The failure log line carries the file name and the reason."""

    def test_copy_failed_line_names_the_file_and_the_reason(self):
        queue = MagicMock()
        queue.get_queue_attributes.return_value = {"Attributes": {"ApproximateNumberOfMessages": "1"}}
        event = {"Records": [{"s3": {"object": {"key": "a/my file.zip", "versionId": "v1"}}}]}
        queue.receive_message.side_effect = [
            {
                "Messages": [
                    {
                        "MessageId": "m1",
                        "ReceiptHandle": "h1",
                        "Body": json.dumps(event),
                        "Attributes": {"SentTimestamp": "1000", "ApproximateReceiveCount": "2"},
                    }
                ]
            },
            {},
        ]
        copier = MagicMock()
        copier.copy.side_effect = marked(client_error("InvalidAccessKeyId"), FailureSide.SOURCE)
        consumer = Consumer(queue, "https://queue", S3EventParser(), copier, worker_threads=1, min_seconds_to_receive=300)

        with self.assertLogs("consumer", level="ERROR") as captured:
            consumer.run(lambda: 900)

        line = captured.records[0].getMessage()
        self.assertIn("action=copy_failed", line)
        self.assertIn("receive_count=2", line)
        failure = json.loads(line.split("failure=", 1)[1])
        self.assertEqual(failure["key"], "a/my file.zip")
        self.assertEqual(failure["version"], "v1")
        self.assertEqual(failure["category"], "key_rejected")


if __name__ == "__main__":
    unittest.main()
