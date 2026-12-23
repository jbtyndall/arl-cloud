import math
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Callable, List, Optional

from aws_lambda_powertools import Logger

import log_events
from failures import failure_fields
from file_copier import FileCopier
from models import CopyResult, MessageOutcome, RunSummary, SourceFile
from s3_events import parse_s3_event
from source_file_missing_error import SourceFileMissingError

SQS_MAX_MESSAGES_PER_RECEIVE = 10
SQS_MAX_LONG_POLL_SECONDS = 20
DEAD_LETTER_POLL_SECONDS = 1
DEAD_LETTER_VISIBILITY_SECONDS = 900
MILLISECONDS_PER_SECOND = 1000
DELETE_REASON_COPIED = "copied"
DELETE_REASON_SOURCE_FILE_MISSING = "source_file_missing"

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
        dead_letter_queue_url: str,
    ):
        self._queue = queue_client
        self._queue_url = queue_url
        self._dead_letter_queue_url = dead_letter_queue_url
        self._copier = copier
        self._worker_threads = worker_threads
        self._min_seconds_to_receive = min_seconds_to_receive
        self._last_receive_count_before_dead_letter = dead_letter_receive_limit - 1

    def run(self, seconds_remaining: Callable[[], float], max_messages: Optional[int] = None) -> RunSummary:
        summary = RunSummary(queue_depth=self._queue_depth())
        logger.info(log_events.RUN_STARTED, queue_depth=summary.queue_depth)

        with ThreadPoolExecutor(max_workers=self._worker_threads) as pool:
            if max_messages is None and self._has_time_to_receive(seconds_remaining):
                self._retry_dead_letters(pool, summary)
            messages_left = math.inf if max_messages is None else max_messages
            while messages_left and self._has_time_to_receive(seconds_remaining):
                messages = self._receive(
                    self._queue_url,
                    min(SQS_MAX_MESSAGES_PER_RECEIVE, messages_left),
                    WaitTimeSeconds=SQS_MAX_LONG_POLL_SECONDS,
                )
                if not messages:
                    break
                messages_left -= len(messages)
                outcomes = list(pool.map(self._handle_message, messages))
                self._add_outcomes(summary, outcomes)
                self._delete_finished(summary, self._queue_url, [outcome for outcome in outcomes if outcome.succeeded])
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
            dead_letter_messages=summary.dead_letter_messages,
        )
        return summary

    def _has_time_to_receive(self, seconds_remaining: Callable[[], float]) -> bool:
        return seconds_remaining() >= self._min_seconds_to_receive + SQS_MAX_LONG_POLL_SECONDS

    def _retry_dead_letters(self, pool: ThreadPoolExecutor, summary: RunSummary) -> None:
        try:
            messages = self._receive(
                self._dead_letter_queue_url,
                SQS_MAX_MESSAGES_PER_RECEIVE,
                WaitTimeSeconds=DEAD_LETTER_POLL_SECONDS,
                VisibilityTimeout=DEAD_LETTER_VISIBILITY_SECONDS,
            )
        except Exception as error:
            summary.dead_letter_checks_failed += 1
            logger.error(log_events.DEAD_LETTER_CHECK_FAILED, **failure_fields(error))
            return
        summary.dead_letter_messages = len(messages)
        outcomes = list(pool.map(partial(self._handle_message, from_dead_letter=True), messages))
        self._add_outcomes(summary, outcomes)
        finished = [outcome for outcome in outcomes if outcome.is_finished]
        for outcome in self._delete_finished(summary, self._dead_letter_queue_url, finished):
            logger.info(
                log_events.DEAD_LETTER_MESSAGE_DELETED,
                message_id=outcome.message_id,
                reason=DELETE_REASON_SOURCE_FILE_MISSING if outcome.source_file_missing else DELETE_REASON_COPIED,
            )

    def _queue_depth(self) -> int:
        attributes = self._queue.get_queue_attributes(
            QueueUrl=self._queue_url, AttributeNames=["ApproximateNumberOfMessages"]
        )
        return int(attributes["Attributes"]["ApproximateNumberOfMessages"])

    def _receive(self, queue_url: str, message_count: int, **receive_arguments) -> List[dict]:
        response = self._queue.receive_message(
            QueueUrl=queue_url,
            MaxNumberOfMessages=message_count,
            MessageSystemAttributeNames=["SentTimestamp", "ApproximateReceiveCount"],
            **receive_arguments,
        )
        return response.get("Messages", [])

    def _handle_message(self, message: dict, from_dead_letter: bool = False) -> MessageOutcome:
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
        if not from_dead_letter and receive_count >= self._last_receive_count_before_dead_letter:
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
            files_missing = 0
            for file_in_progress in files:
                try:
                    result = self._copier.copy(file_in_progress)
                except SourceFileMissingError as error:
                    if not from_dead_letter:
                        raise
                    self._log_message_failure(message_id, receive_count, file_in_progress, error)
                    files_missing += 1
                    continue
                if result is CopyResult.SAVED:
                    outcome.files_saved += 1
                else:
                    outcome.files_skipped += 1
            outcome.source_file_missing = files_missing > 0
            outcome.succeeded = not outcome.source_file_missing
        except Exception as error:
            self._log_message_failure(message_id, receive_count, file_in_progress, error)
        return outcome

    @staticmethod
    def _log_message_failure(
        message_id: str, receive_count: int, source_file: Optional[SourceFile], error: Exception
    ) -> None:
        logger.error(
            log_events.MESSAGE_FAILED,
            message_id=message_id,
            receive_count=receive_count,
            key=source_file.key if source_file else None,
            version=source_file.version_id if source_file else None,
            **failure_fields(error),
        )

    @staticmethod
    def _add_outcomes(summary: RunSummary, outcomes: List[MessageOutcome]) -> None:
        for outcome in outcomes:
            summary.files_saved += outcome.files_saved
            summary.files_skipped += outcome.files_skipped
            summary.test_messages += outcome.is_test_message
            summary.messages_failed += not outcome.succeeded
            if outcome.age_seconds is not None:
                summary.oldest_message_age_seconds = max(summary.oldest_message_age_seconds or 0, outcome.age_seconds)

    def _delete_finished(
        self, summary: RunSummary, queue_url: str, outcomes: List[MessageOutcome]
    ) -> List[MessageOutcome]:
        if not outcomes:
            return []
        entries = [
            {"Id": str(index), "ReceiptHandle": outcome.receipt_handle} for index, outcome in enumerate(outcomes)
        ]
        response = self._queue.delete_message_batch(QueueUrl=queue_url, Entries=entries)
        deleted = [outcomes[int(success["Id"])] for success in response.get("Successful", [])]
        summary.messages_deleted += len(deleted)
        for failure in response.get("Failed", []):
            logger.error(log_events.DELETE_MESSAGE_FAILED, entry_id=failure.get("Id"), code=failure.get("Code"))
        return deleted
