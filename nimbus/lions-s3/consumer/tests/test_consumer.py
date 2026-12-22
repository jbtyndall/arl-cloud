"""Tests for the queue consumer: what gets deleted, what is retried, and when it stops receiving."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))

from consumer import Consumer  # noqa: E402
from copy_result import CopyResult  # noqa: E402
from s3_event_parser import S3EventParser  # noqa: E402


def message(message_id, key="a/b.zip", receive_count="1", body=None):
    """Build a fake SQS message.

    Args:
        message_id: Message ID.
        key: Object key in the S3 event.
        receive_count: Value for ApproximateReceiveCount.
        body: Override the body.

    Returns:
        A message dictionary like boto3 returns.
    """
    event = {"Records": [{"s3": {"object": {"key": key, "versionId": "v1"}}}]}
    return {
        "MessageId": message_id,
        "ReceiptHandle": f"handle-{message_id}",
        "Body": body if body is not None else json.dumps(event),
        "Attributes": {"SentTimestamp": "1000", "ApproximateReceiveCount": receive_count},
    }


def build_consumer(batches, copy_side_effect=None, min_seconds=300):
    """Create a Consumer with a fake queue that returns the given batches, then empty.

    Args:
        batches: List of message lists, one per receive call.
        copy_side_effect: Behavior of the fake copier. Defaults to always SAVED.
        min_seconds: Value for min_seconds_to_receive.

    Returns:
        A tuple of the consumer, the fake queue, and the fake copier.
    """
    queue = MagicMock()
    queue.get_queue_attributes.return_value = {"Attributes": {"ApproximateNumberOfMessages": "5"}}
    queue.receive_message.side_effect = [{"Messages": batch} for batch in batches] + [{}]
    queue.delete_message_batch.side_effect = lambda QueueUrl, Entries: {"Successful": [{"Id": e["Id"]} for e in Entries]}
    copier = MagicMock()
    copier.copy.side_effect = copy_side_effect or (lambda source_file: CopyResult.SAVED)
    consumer = Consumer(queue, "https://queue", S3EventParser(), copier, worker_threads=2, min_seconds_to_receive=min_seconds)
    return consumer, queue, copier


class ConsumerTests(unittest.TestCase):
    """Behavior of Consumer.run."""

    def test_deletes_messages_after_a_successful_copy(self):
        consumer, queue, _ = build_consumer([[message("1"), message("2")]])
        summary = consumer.run(lambda: 900)
        self.assertEqual(summary.files_saved, 2)
        self.assertEqual(summary.messages_deleted, 2)
        self.assertEqual(summary.files_failed, 0)

    def test_failed_copy_is_not_deleted_and_does_not_stop_the_batch(self):
        def copy(source_file):
            if source_file.key == "bad.zip":
                raise RuntimeError("boom")
            return CopyResult.SAVED

        consumer, queue, _ = build_consumer([[message("1", key="bad.zip"), message("2", key="good.zip")]], copy)
        summary = consumer.run(lambda: 900)
        deleted_handles = [e["ReceiptHandle"] for call in queue.delete_message_batch.call_args_list for e in call.kwargs["Entries"]]
        self.assertEqual(deleted_handles, ["handle-2"])
        self.assertEqual(summary.files_failed, 1)
        self.assertEqual(summary.files_saved, 1)

    def test_test_event_is_deleted_without_copying(self):
        body = json.dumps({"Service": "Amazon S3", "Event": "s3:TestEvent"})
        consumer, queue, copier = build_consumer([[message("1", body=body)]])
        summary = consumer.run(lambda: 900)
        copier.copy.assert_not_called()
        self.assertEqual(summary.test_messages, 1)
        self.assertEqual(summary.messages_deleted, 1)

    def test_malformed_message_is_retried_not_deleted(self):
        consumer, queue, _ = build_consumer([[message("1", body="not json")]])
        summary = consumer.run(lambda: 900)
        queue.delete_message_batch.assert_not_called()
        self.assertEqual(summary.files_failed, 1)

    def test_skipped_files_still_delete_the_message(self):
        consumer, queue, _ = build_consumer([[message("1")]], lambda source_file: CopyResult.SKIPPED)
        summary = consumer.run(lambda: 900)
        self.assertEqual(summary.files_skipped, 1)
        self.assertEqual(summary.messages_deleted, 1)

    def test_does_not_receive_when_time_is_short(self):
        consumer, queue, _ = build_consumer([[message("1")]])
        summary = consumer.run(lambda: 100)
        queue.receive_message.assert_not_called()
        self.assertEqual(summary.files_saved, 0)

    def test_stops_when_the_queue_is_empty(self):
        consumer, queue, _ = build_consumer([])
        consumer.run(lambda: 900)
        self.assertEqual(queue.receive_message.call_count, 1)

    def test_records_the_oldest_message_age(self):
        consumer, _, _ = build_consumer([[message("1")]])
        summary = consumer.run(lambda: 900)
        self.assertGreater(summary.max_message_age_seconds, 0)


if __name__ == "__main__":
    unittest.main()
