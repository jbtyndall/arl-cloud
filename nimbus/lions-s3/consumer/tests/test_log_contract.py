import io
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import sys_path_setup
from botocore.exceptions import ClientError

import alert_log_reader
import log_events
from alert_log_reader import AlertLogReader
from captured_logs import CapturedLogs
from consumer import Consumer
from failures import FailingSystem, tag_failures_from
from file_copier import FileCopier
from alert_fixtures import ALARM_CHANGED_AT, alert_settings

SOURCE_MODIFIED_AT = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
GOOD_KEY = "mda/2026/12/21/good file.zip"
BAD_KEY = "mda/2026/12/21/bad.zip"


def queue_message(message_id: str, key: str) -> dict:
    body = '{"Records":[{"s3":{"object":{"key":"%s","versionId":"v1"}}}]}' % key.replace(" ", "+")
    return {
        "MessageId": message_id,
        "ReceiptHandle": "h" + message_id,
        "Body": body,
        "Attributes": {"SentTimestamp": "1000", "ApproximateReceiveCount": "2"},
    }


def rejected_key_error() -> ClientError:
    try:
        with tag_failures_from(FailingSystem.SOURCE):
            raise ClientError({"Error": {"Code": "InvalidAccessKeyId", "Message": "x"}}, "HeadObject")
    except ClientError as error:
        return error


def build_consumer() -> Consumer:
    def source_head(Bucket, Key, **kwargs):
        if Key == BAD_KEY:
            raise rejected_key_error()
        return {"LastModified": SOURCE_MODIFIED_AT, "ContentLength": 5}

    destination_head_results = iter(
        [ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject"), {"ContentLength": 5}]
    )

    def destination_head(Bucket, Key):
        result = next(destination_head_results)
        if isinstance(result, Exception):
            raise result
        return result

    source = MagicMock()
    source.head_object.side_effect = source_head
    source.get_object.return_value = {"Body": io.BytesIO(b"hello")}
    destination = MagicMock()
    destination.head_object.side_effect = destination_head

    queue = MagicMock()
    queue.get_queue_attributes.return_value = {"Attributes": {"ApproximateNumberOfMessages": "2"}}
    queue.receive_message.side_effect = [
        {},
        {"Messages": [queue_message("m1", GOOD_KEY), queue_message("m2", BAD_KEY)]},
        {},
    ]
    queue.delete_message_batch.return_value = {"Successful": [{"Id": "0"}]}
    copier = FileCopier(source, destination, "source-bucket", "destination-bucket")
    return Consumer(
        queue,
        "https://queue",
        copier,
        worker_threads=1,
        min_seconds_to_receive=300,
        dead_letter_receive_limit=5,
        dead_letter_queue_url="https://queue-dlq",
    )


class LogContractTests(unittest.TestCase):
    def test_the_reader_understands_what_the_consumer_writes(self):
        logs = CapturedLogs()
        self.addCleanup(logs.stop)
        build_consumer().run(lambda: 900)

        log_events_for_reader = [
            {
                "timestamp": int((ALARM_CHANGED_AT - timedelta(minutes=10 - index)).timestamp() * 1000),
                "message": line,
            }
            for index, line in enumerate(logs.lines)
        ]
        logs_client = MagicMock()
        logs_client.get_paginator.return_value.paginate.return_value = [{"events": log_events_for_reader}]

        report = AlertLogReader(logs_client, alert_settings()).read(ALARM_CHANGED_AT, ALARM_CHANGED_AT)

        self.assertEqual([failed_file.key for failed_file in report.failed_files], [BAD_KEY])
        self.assertEqual(report.failed_files[0].category, "source_key_rejected")
        self.assertEqual(report.failed_files[0].attempts, 2)
        self.assertEqual(report.files_waiting, 2)
        self.assertIsNotNone(report.last_file_saved_at)
        self.assertIsNotNone(report.last_run_at)

    def test_the_reader_and_the_consumer_use_the_same_event_names(self):
        self.assertEqual(alert_log_reader.MESSAGE_FAILED, log_events.MESSAGE_FAILED)
        self.assertEqual(alert_log_reader.RUN_FAILED, log_events.RUN_FAILED)
        self.assertEqual(alert_log_reader.RUN_STARTED, log_events.RUN_STARTED)
        self.assertEqual(alert_log_reader.RUN_FINISHED, log_events.RUN_FINISHED)
        self.assertEqual(alert_log_reader.FILE_SAVED, log_events.FILE_SAVED)
        self.assertEqual(alert_log_reader.DEAD_LETTER_CHECK_FAILED, log_events.DEAD_LETTER_CHECK_FAILED)


if __name__ == "__main__":
    unittest.main()
