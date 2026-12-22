"""Drains the partner's queue: receive, copy, then delete only what succeeded."""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List

from failure_classifier import FailureClassifier
from file_copier import FileCopier
from copy_result import CopyResult
from message_outcome import MessageOutcome
from run_summary import RunSummary
from s3_event_parser import S3EventParser

MAX_MESSAGES_PER_RECEIVE = 10
LONG_POLL_SECONDS = 20
RECEIVE_COUNT_WARNING = 4

logger = logging.getLogger(__name__)


class Consumer:
    """Reads queue messages, copies the files they name, and deletes the messages that succeeded."""

    def __init__(
        self,
        queue_client,
        queue_url: str,
        parser: S3EventParser,
        copier: FileCopier,
        worker_threads: int,
        min_seconds_to_receive: int,
    ):
        """Create a consumer.

        Args:
            queue_client: boto3 SQS client that uses the partner's access key.
            queue_url: URL of the partner's queue.
            parser: Turns a message body into files.
            copier: Copies one file.
            worker_threads: Files handled in parallel.
            min_seconds_to_receive: Receive a new batch only if at least this many seconds remain. Receiving
                messages that cannot be finished uses up their five tries before the dead-letter queue.
        """
        self._queue = queue_client
        self._queue_url = queue_url
        self._parser = parser
        self._copier = copier
        self._worker_threads = worker_threads
        self._min_seconds_to_receive = min_seconds_to_receive

    def run(self, seconds_remaining: Callable[[], float]) -> RunSummary:
        """Process batches until the queue is empty or time is short.

        Args:
            seconds_remaining: Returns how many seconds the Lambda has left.

        Returns:
            Counts for the run.

        Raises:
            ClientError: If the queue cannot be read, for example the key was rotated and the secret is stale.
        """
        summary = RunSummary(queue_depth=self._queue_depth())
        logger.info("action=run_start queue_depth=%d", summary.queue_depth)

        with ThreadPoolExecutor(max_workers=self._worker_threads) as pool:
            while seconds_remaining() >= self._min_seconds_to_receive + LONG_POLL_SECONDS:
                messages = self._receive()
                if not messages:
                    break
                outcomes = list(pool.map(self._handle_message, messages))
                self._record(summary, outcomes)
                self._delete_succeeded(summary, outcomes)

        logger.info(
            "action=run_end saved=%d skipped=%d failed=%d test_messages=%d deleted=%d",
            summary.files_saved,
            summary.files_skipped,
            summary.files_failed,
            summary.test_messages,
            summary.messages_deleted,
        )
        return summary

    def _queue_depth(self) -> int:
        """Read how many messages are waiting.

        Returns:
            The approximate number of visible messages.
        """
        attributes = self._queue.get_queue_attributes(
            QueueUrl=self._queue_url, AttributeNames=["ApproximateNumberOfMessages"]
        )
        return int(attributes["Attributes"]["ApproximateNumberOfMessages"])

    def _receive(self) -> List[dict]:
        """Receive one batch of messages with long polling.

        Returns:
            Up to ten messages, or an empty list if the queue is empty.
        """
        response = self._queue.receive_message(
            QueueUrl=self._queue_url,
            MaxNumberOfMessages=MAX_MESSAGES_PER_RECEIVE,
            WaitTimeSeconds=LONG_POLL_SECONDS,
            MessageSystemAttributeNames=["SentTimestamp", "ApproximateReceiveCount"],
        )
        return response.get("Messages", [])

    def _handle_message(self, message: dict) -> MessageOutcome:
        """Copy every file named in one message. Never raises, so one bad message cannot stop the batch.

        Args:
            message: An SQS message.

        Returns:
            The outcome. If succeeded is False the message is left in the queue and retried later.
        """
        message_id = message["MessageId"]
        attributes = message.get("Attributes", {})
        sent_ms = attributes.get("SentTimestamp")
        outcome = MessageOutcome(
            message_id=message_id,
            receipt_handle=message["ReceiptHandle"],
            succeeded=False,
            age_seconds=(time.time() - int(sent_ms) / 1000) if sent_ms else None,
        )
        receive_count = int(attributes.get("ApproximateReceiveCount", "1"))
        if receive_count >= RECEIVE_COUNT_WARNING:
            logger.warning(
                "action=near_dead_letter message_id=%s receive_count=%d (the partner's dead-letter queue takes it at 5)",
                message_id,
                receive_count,
            )

        current_file = None
        try:
            files = self._parser.parse(message["Body"])
            if not files:
                outcome.is_test_message = True
                outcome.succeeded = True
                logger.info("action=test_message message_id=%s", message_id)
                return outcome
            for source_file in files:
                current_file = source_file
                if self._copier.copy(source_file) is CopyResult.SAVED:
                    outcome.files_saved += 1
                else:
                    outcome.files_skipped += 1
            outcome.succeeded = True
        except Exception as error:
            failure = FailureClassifier.to_log_fields(error)
            failure["key"] = current_file.key if current_file else None
            failure["version"] = current_file.version_id if current_file else None
            logger.error(
                "action=copy_failed message_id=%s receive_count=%d failure=%s",
                message_id,
                receive_count,
                json.dumps(failure),
            )
        return outcome

    @staticmethod
    def _record(summary: RunSummary, outcomes: List[MessageOutcome]) -> None:
        """Add a batch's outcomes to the run's counts.

        Args:
            summary: The run's counts, updated in place.
            outcomes: Outcomes for one batch.
        """
        for outcome in outcomes:
            summary.files_saved += outcome.files_saved
            summary.files_skipped += outcome.files_skipped
            summary.test_messages += 1 if outcome.is_test_message else 0
            summary.files_failed += 0 if outcome.succeeded else 1
            if outcome.age_seconds is not None:
                summary.max_message_age_seconds = max(summary.max_message_age_seconds or 0, outcome.age_seconds)

    def _delete_succeeded(self, summary: RunSummary, outcomes: List[MessageOutcome]) -> None:
        """Delete the messages whose files are all safely handled.

        Args:
            summary: The run's counts, updated in place.
            outcomes: Outcomes for one batch.
        """
        entries = [
            {"Id": str(index), "ReceiptHandle": outcome.receipt_handle}
            for index, outcome in enumerate(outcomes)
            if outcome.succeeded
        ]
        if not entries:
            return
        response = self._queue.delete_message_batch(QueueUrl=self._queue_url, Entries=entries)
        summary.messages_deleted += len(response.get("Successful", []))
        for failure in response.get("Failed", []):
            logger.error("action=delete_message_failed id=%s code=%s", failure.get("Id"), failure.get("Code"))
