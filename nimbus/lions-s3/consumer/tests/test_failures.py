import json
import unittest
from unittest.mock import MagicMock

import sys_path_setup
from botocore.exceptions import ClientError, ConnectTimeoutError, EndpointConnectionError

import log_events
from captured_logs import CapturedLogs
from consumer import Consumer
from failures import FailingSystem, FailureCategory, classify, failure_fields, tag_failures_from


def client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "HeadObject")


def tagged(error: Exception, system: FailingSystem) -> Exception:
    try:
        with tag_failures_from(system):
            raise error
    except Exception as raised:
        return raised


class ClassifyTests(unittest.TestCase):
    def test_rejected_source_key_is_source_key_rejected(self):
        for code in ("InvalidAccessKeyId", "SignatureDoesNotMatch", "InvalidClientTokenId", "403"):
            error = tagged(client_error(code), FailingSystem.SOURCE)
            self.assertEqual(classify(error), FailureCategory.SOURCE_KEY_REJECTED, code)

    def test_named_access_denied_from_the_source_is_not_a_rejected_key(self):
        error = tagged(client_error("AccessDenied"), FailingSystem.SOURCE)
        self.assertEqual(classify(error), FailureCategory.OTHER)

    def test_access_denied_from_the_destination_is_destination_denied(self):
        error = tagged(client_error("AccessDenied"), FailingSystem.DESTINATION)
        self.assertEqual(classify(error), FailureCategory.DESTINATION_DENIED)

    def test_access_denied_wrapped_in_an_upload_error_is_destination_denied(self):
        error = tagged(
            RuntimeError("Failed to upload x: An error occurred (AccessDenied) when calling the PutObject operation"),
            FailingSystem.DESTINATION,
        )
        self.assertEqual(classify(error), FailureCategory.DESTINATION_DENIED)

    def test_network_errors_from_the_source_are_source_unreachable(self):
        for error in (ConnectTimeoutError(endpoint_url="https://x"), EndpointConnectionError(endpoint_url="https://x")):
            self.assertEqual(classify(error), FailureCategory.SOURCE_UNREACHABLE)

    def test_network_errors_from_the_destination_are_not_blamed_on_the_source(self):
        error = tagged(ConnectTimeoutError(endpoint_url="https://x"), FailingSystem.DESTINATION)
        self.assertEqual(classify(error), FailureCategory.OTHER)

    def test_any_error_from_secrets_is_other(self):
        error = tagged(client_error("AccessDeniedException"), FailingSystem.SECRETS)
        self.assertEqual(classify(error), FailureCategory.OTHER)

    def test_unknown_error_is_other(self):
        self.assertEqual(classify(ValueError("boom")), FailureCategory.OTHER)

    def test_tagging_keeps_the_original_exception_type(self):
        with self.assertRaises(ClientError):
            with tag_failures_from(FailingSystem.SOURCE):
                raise client_error("403")

    def test_failure_fields_cap_the_error_text(self):
        fields = failure_fields(ValueError("x" * 2000))
        self.assertEqual(fields["category"], "other")
        self.assertLessEqual(len(fields["error"]), 500)


class MessageFailedLogTests(unittest.TestCase):
    def test_log_line_names_the_file_and_the_reason(self):
        queue = MagicMock()
        queue.get_queue_attributes.return_value = {"Attributes": {"ApproximateNumberOfMessages": "1"}}
        s3_event = {"Records": [{"s3": {"object": {"key": "a/my file.zip", "versionId": "v1"}}}]}
        queue.receive_message.side_effect = [
            {},
            {
                "Messages": [
                    {
                        "MessageId": "m1",
                        "ReceiptHandle": "h1",
                        "Body": json.dumps(s3_event),
                        "Attributes": {"SentTimestamp": "1000", "ApproximateReceiveCount": "2"},
                    }
                ]
            },
            {},
        ]
        copier = MagicMock()
        copier.copy.side_effect = tagged(client_error("InvalidAccessKeyId"), FailingSystem.SOURCE)
        consumer = Consumer(
            queue,
            "https://queue",
            copier,
            worker_threads=1,
            min_seconds_to_receive=300,
            dead_letter_receive_limit=5,
            dead_letter_queue_url="https://queue-dlq",
        )
        logs = CapturedLogs()
        self.addCleanup(logs.stop)

        consumer.run(lambda: 900)

        failure = next(event for event in logs.events() if event["message"] == log_events.MESSAGE_FAILED)
        self.assertEqual(failure["receive_count"], 2)
        self.assertEqual(failure["key"], "a/my file.zip")
        self.assertEqual(failure["version"], "v1")
        self.assertEqual(failure["category"], "source_key_rejected")


if __name__ == "__main__":
    unittest.main()
