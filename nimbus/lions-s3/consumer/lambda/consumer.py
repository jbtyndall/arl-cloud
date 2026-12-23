import math
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Optional

from aws_lambda_powertools import Logger

import log_events
from failures import failure_fields
from file_copier import FileCopier
from models import CopyResult, MessageOutcome, RunSummary
from s3_events import parse_s3_event

SQS_MAX_MESSAGES_PER_RECEIVE = 10
SQS_MAX_LONG_POLL_SECONDS = 20
MILLISECONDS_PER_SECOND = 1000

logger = Logger()


class Consumer:
    def __init__(
        self,
        queue_client,
        queue_url: str,
        copier: FileCopier,
        worker_threads: int,
        min_seconds_to_receive: int,
        dead_letter_receive_limit: int,
    ):
        self._queue = queue_client
        self._queue_url = queue_url
        self._copier = copier
        self._worker_threads = worker_threads
        self._min_seconds_to_receive = min_seconds_to_receive
        self._last_receive_count_before_dead_letter = dead_letter_receive_limit - 1

    def run(self, seconds_remaining: Callable[[], float], max_messages: Optional[int] = None) -> RunSummary:
        summary = RunSummary(queue_depth=self._queue_depth())
        logger.info(log_events.RUN_STARTED, queue_depth=summary.queue_depth)

        with ThreadPoolExecutor(max_workers=self._worker_threads) as pool:
            messages_left = math.inf if max_messages is None else max_messages
            while messages_left and seconds_remaining() >= self._min_seconds_to_receive + SQS_MAX_LONG_POLL_SECONDS:
                messages = self._receive(min(SQS_MAX_MESSAGES_PER_RECEIVE, messages_left))
                if not messages:
                    break
                messages_left -= len(messages)
                outcomes = list(pool.map(self._handle_message, messages))
                self._add_outcomes(summary, outcomes)
                self._delete_succeeded(summary, outcomes)
                if not any(outcome.succeeded for outcome in outcomes):
                    logger.warning(log_events.RUN_STOPPED_EVERY_MESSAGE_FAILED, messages_failed=len(outcomes))
                    break

        logger.info(
            log_events.RUN_FINISHED,
            files_saved=summary.files_saved,
            files_skipped=summary.files_skipped,
            messages_failed=summary.messages_failed,
            test_messages=summary.test_messages,
            messages_deleted=summary.messages_deleted,
            oldest_message_age_seconds=summary.oldest_message_age_seconds,
        )
        return summary

    def _queue_depth(self) -> int:
        attributes = self._queue.get_queue_attributes(
            QueueUrl=self._queue_url, AttributeNames=["ApproximateNumberOfMessages"]
        )
        return int(attributes["Attributes"]["ApproximateNumberOfMessages"])

    def _receive(self, message_count: int) -> List[dict]:
        response = self._queue.receive_message(
            QueueUrl=self._queue_url,
            MaxNumberOfMessages=message_count,
            WaitTimeSeconds=SQS_MAX_LONG_POLL_SECONDS,
            MessageSystemAttributeNames=["SentTimestamp", "ApproximateReceiveCount"],
        )
        return response.get("Messages", [])

    def _handle_message(self, message: dict) -> MessageOutcome:
        message_id = message["MessageId"]
        attributes = message.get("Attributes", {})
        sent_timestamp_ms = attributes.get("SentTimestamp")
        outcome = MessageOutcome(
            message_id=message_id,
            receipt_handle=message["ReceiptHandle"],
            age_seconds=(time.time() - int(sent_timestamp_ms) / MILLISECONDS_PER_SECOND)
            if sent_timestamp_ms
            else None,
        )
        receive_count = int(attributes.get("ApproximateReceiveCount", "1"))
        if receive_count >= self._last_receive_count_before_dead_letter:
            logger.warning(
                log_events.MESSAGE_NEAR_DEAD_LETTER_LIMIT, message_id=message_id, receive_count=receive_count
            )

        file_in_progress = None
        try:
            files = parse_s3_event(message["Body"])
            if not files:
                outcome.is_test_message = True
                outcome.succeeded = True
                logger.info(log_events.TEST_MESSAGE_DELETED, message_id=message_id)
                return outcome
            for file_in_progress in files:
                if self._copier.copy(file_in_progress) is CopyResult.SAVED:
                    outcome.files_saved += 1
                else:
                    outcome.files_skipped += 1
            outcome.succeeded = True
        except Exception as error:
            logger.error(
                log_events.MESSAGE_FAILED,
                message_id=message_id,
                receive_count=receive_count,
                key=file_in_progress.key if file_in_progress else None,
                version=file_in_progress.version_id if file_in_progress else None,
                **failure_fields(error),
            )
        return outcome

    @staticmethod
    def _add_outcomes(summary: RunSummary, outcomes: List[MessageOutcome]) -> None:
        for outcome in outcomes:
            summary.files_saved += outcome.files_saved
            summary.files_skipped += outcome.files_skipped
            summary.test_messages += outcome.is_test_message
            summary.messages_failed += not outcome.succeeded
            if outcome.age_seconds is not None:
                summary.oldest_message_age_seconds = max(summary.oldest_message_age_seconds or 0, outcome.age_seconds)

    def _delete_succeeded(self, summary: RunSummary, outcomes: List[MessageOutcome]) -> None:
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
            logger.error(log_events.DELETE_MESSAGE_FAILED, entry_id=failure.get("Id"), code=failure.get("Code"))
