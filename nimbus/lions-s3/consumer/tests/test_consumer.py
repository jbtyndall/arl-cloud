import json
import unittest
from unittest.mock import MagicMock

import sys_path_setup

from consumer import Consumer
from models import CopyResult

DEAD_LETTER_LIMIT = 5


def message(message_id, key="a/b.zip", receive_count="1", body=None):
    s3_event = {"Records": [{"s3": {"object": {"key": key, "versionId": "v1"}}}]}
    return {
        "MessageId": message_id,
        "ReceiptHandle": f"handle-{message_id}",
        "Body": body if body is not None else json.dumps(s3_event),
        "Attributes": {"SentTimestamp": "1000", "ApproximateReceiveCount": receive_count},
    }


def build_consumer(batches, copy_side_effect=None, min_seconds=300):
    queue = MagicMock()
    queue.get_queue_attributes.return_value = {"Attributes": {"ApproximateNumberOfMessages": "5"}}
    queue.receive_message.side_effect = [{"Messages": batch} for batch in batches] + [{}]
    queue.delete_message_batch.side_effect = lambda QueueUrl, Entries: {
        "Successful": [{"Id": entry["Id"]} for entry in Entries]
    }
    copier = MagicMock()
    copier.copy.side_effect = copy_side_effect or (lambda source_file: CopyResult.SAVED)
    consumer = Consumer(
        queue,
        "https://queue",
        copier,
        worker_threads=2,
        min_seconds_to_receive=min_seconds,
        dead_letter_receive_limit=DEAD_LETTER_LIMIT,
    )
    return consumer, queue, copier


def deleted_receipt_handles(queue):
    return [
        entry["ReceiptHandle"]
        for call in queue.delete_message_batch.call_args_list
        for entry in call.kwargs["Entries"]
    ]


class ConsumerRunTests(unittest.TestCase):
    def test_deletes_messages_after_a_successful_copy(self):
        consumer, _, _ = build_consumer([[message("1"), message("2")]])
        summary = consumer.run(lambda: 900)
        self.assertEqual(summary.files_saved, 2)
        self.assertEqual(summary.messages_deleted, 2)
        self.assertEqual(summary.messages_failed, 0)

    def test_failed_copy_is_not_deleted_and_does_not_stop_the_batch(self):
        def copy(source_file):
            if source_file.key == "bad.zip":
                raise RuntimeError("boom")
            return CopyResult.SAVED

        consumer, queue, _ = build_consumer([[message("1", key="bad.zip"), message("2", key="good.zip")]], copy)
        summary = consumer.run(lambda: 900)
        self.assertEqual(deleted_receipt_handles(queue), ["handle-2"])
        self.assertEqual(summary.messages_failed, 1)
        self.assertEqual(summary.files_saved, 1)

    def test_test_event_is_deleted_without_copying(self):
        body = json.dumps({"Service": "Amazon S3", "Event": "s3:TestEvent"})
        consumer, _, copier = build_consumer([[message("1", body=body)]])
        summary = consumer.run(lambda: 900)
        copier.copy.assert_not_called()
        self.assertEqual(summary.test_messages, 1)
        self.assertEqual(summary.messages_deleted, 1)

    def test_malformed_message_is_retried_not_deleted(self):
        consumer, queue, _ = build_consumer([[message("1", body="not json")]])
        summary = consumer.run(lambda: 900)
        queue.delete_message_batch.assert_not_called()
        self.assertEqual(summary.messages_failed, 1)

    def test_skipped_files_still_delete_the_message(self):
        consumer, _, _ = build_consumer([[message("1")]], lambda source_file: CopyResult.SKIPPED)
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

    def test_stops_when_every_message_in_a_batch_fails(self):
        def copy(source_file):
            raise RuntimeError("boom")

        consumer, queue, _ = build_consumer([[message("1"), message("2")], [message("3")]], copy)
        summary = consumer.run(lambda: 900)
        self.assertEqual(queue.receive_message.call_count, 1)
        self.assertEqual(summary.messages_failed, 2)

    def test_continues_when_one_message_in_a_batch_succeeds(self):
        def copy(source_file):
            if source_file.key == "bad.zip":
                raise RuntimeError("boom")
            return CopyResult.SAVED

        batches = [[message("1", key="bad.zip"), message("2", key="good.zip")], [message("3", key="good.zip")]]
        consumer, _, _ = build_consumer(batches, copy)
        summary = consumer.run(lambda: 900)
        self.assertEqual(summary.files_saved, 2)

    def test_receives_no_more_than_the_requested_messages(self):
        consumer, queue, _ = build_consumer([[message("1")], [message("2")]])
        summary = consumer.run(lambda: 900, max_messages=1)
        self.assertEqual(queue.receive_message.call_count, 1)
        self.assertEqual(queue.receive_message.call_args.kwargs["MaxNumberOfMessages"], 1)
        self.assertEqual(summary.messages_deleted, 1)

    def test_requests_full_batches_without_a_limit(self):
        consumer, queue, _ = build_consumer([[message("1")]])
        consumer.run(lambda: 900)
        self.assertEqual(queue.receive_message.call_args.kwargs["MaxNumberOfMessages"], 10)

    def test_records_the_oldest_message_age(self):
        consumer, _, _ = build_consumer([[message("1")]])
        summary = consumer.run(lambda: 900)
        self.assertGreater(summary.oldest_message_age_seconds, 0)


if __name__ == "__main__":
    unittest.main()
