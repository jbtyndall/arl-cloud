"""Proves the notifier reads what the consumer writes, by running the real consumer and the real reader together."""

import io
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "notifier"))

from alert_log_reader import FILTER_PATTERN, AlertLogReader  # noqa: E402
from consumer import Consumer  # noqa: E402
from failure_classifier import FailureClassifier  # noqa: E402
from failure_side import FailureSide  # noqa: E402
from file_copier import FileCopier  # noqa: E402
from s3_event_parser import S3EventParser  # noqa: E402

ANCHOR = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
SOURCE_TIME = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
GOOD_KEY = "mda/2026/12/21/good file.zip"
BAD_KEY = "mda/2026/12/21/bad.zip"


def queue_message(message_id: str, key: str) -> dict:
    """Build a queue message for one file.

    Args:
        message_id: Message ID.
        key: Object key.

    Returns:
        An SQS message.
    """
    body = '{"Records":[{"s3":{"object":{"key":"%s","versionId":"v1"}}}]}' % key.replace(" ", "+")
    return {
        "MessageId": message_id,
        "ReceiptHandle": "h" + message_id,
        "Body": body,
        "Attributes": {"SentTimestamp": "1000", "ApproximateReceiveCount": "2"},
    }


def rejected_key_error() -> ClientError:
    """Build the error the partner returns for a rejected key, marked as coming from the partner side.

    Returns:
        The marked error.
    """
    try:
        with FailureClassifier.side(FailureSide.SOURCE):
            raise ClientError({"Error": {"Code": "InvalidAccessKeyId", "Message": "x"}}, "HeadObject")
    except ClientError as error:
        return error


def build_consumer() -> Consumer:
    """Build the real consumer and copier over fake clients. One file saves and one fails on a rejected key.

    Returns:
        The consumer.
    """

    def source_head(Bucket, Key, **kwargs):
        if Key == BAD_KEY:
            raise rejected_key_error()
        return {"LastModified": SOURCE_TIME, "ContentLength": 5}

    landing_results = iter(
        [ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject"), {"ContentLength": 5}]
    )

    def landing_head(Bucket, Key):
        result = next(landing_results)
        if isinstance(result, Exception):
            raise result
        return result

    source = MagicMock()
    source.head_object.side_effect = source_head
    source.get_object.return_value = {"Body": io.BytesIO(b"hello")}
    landing = MagicMock()
    landing.head_object.side_effect = landing_head

    queue = MagicMock()
    queue.get_queue_attributes.return_value = {"Attributes": {"ApproximateNumberOfMessages": "2"}}
    queue.receive_message.side_effect = [
        {"Messages": [queue_message("m1", GOOD_KEY), queue_message("m2", BAD_KEY)]},
        {},
    ]
    queue.delete_message_batch.return_value = {"Successful": [{"Id": "0"}]}
    copier = FileCopier(source, landing, "source-bucket", "landing-bucket")
    return Consumer(queue, "https://queue", S3EventParser(), copier, worker_threads=1, min_seconds_to_receive=300)


class LogContractTests(unittest.TestCase):
    """The consumer's log fields and the notifier's reader must agree."""

    def test_the_reader_understands_what_the_consumer_writes(self):
        with self.assertLogs(level="INFO") as captured:
            build_consumer().run(lambda: 900)

        events = [
            {
                "timestamp": int((ANCHOR - timedelta(minutes=10 - index)).timestamp() * 1000),
                "message": f"[{record.levelname}]\t2026\tid\t{record.getMessage()}\n",
            }
            for index, record in enumerate(captured.records)
        ]
        logs = MagicMock()
        logs.filter_log_events.return_value = {"events": events}

        findings = AlertLogReader(logs, "/aws/lambda/lions-consumer").read(ANCHOR, ANCHOR)

        self.assertEqual([item.key for item in findings.failed_files], [BAD_KEY])
        self.assertEqual(findings.failed_files[0].category, "key_rejected")
        self.assertEqual(findings.failed_files[0].attempt, 2)
        self.assertEqual(findings.files_waiting, 2)
        self.assertIsNotNone(findings.last_saved)
        self.assertIsNotNone(findings.last_run)

    def test_the_filter_pattern_names_the_fields_the_consumer_writes(self):
        for action in ("copy_failed", "run_failed", "create", "run_start"):
            self.assertIn('\\"action\\":\\"' + action + '\\"', FILTER_PATTERN)


if __name__ == "__main__":
    unittest.main()
