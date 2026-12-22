"""Copies one file from the partner's bucket to the Nimbus landing bucket."""

import logging
from datetime import datetime
from typing import Optional

from boto3.s3.transfer import TransferConfig
from botocore.exceptions import ClientError

from copy_result import CopyResult
from failure_classifier import FailureClassifier
from failure_side import FailureSide
from source_file import SourceFile
from structured_log import log_event

SOURCE_VERSION_METADATA = "source-version-id"
SOURCE_MODIFIED_METADATA = "source-last-modified"
NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}

logger = logging.getLogger(__name__)


class FileCopier:
    """Streams a file between buckets and decides whether it needs copying at all."""

    def __init__(self, source_s3, landing_s3, source_bucket: str, landing_bucket: str):
        """Create a copier.

        Args:
            source_s3: boto3 S3 client that uses the partner's access key.
            landing_s3: boto3 S3 client that uses the Lambda role.
            source_bucket: Partner bucket name.
            landing_bucket: Nimbus landing bucket name.
        """
        self._source_s3 = source_s3
        self._landing_s3 = landing_s3
        self._source_bucket = source_bucket
        self._landing_bucket = landing_bucket
        self._transfer_config = TransferConfig(use_threads=False)

    def copy(self, source_file: SourceFile) -> CopyResult:
        """Copy one file version unless the landing bucket already has it or something newer.

        Newer wins because the partner sends events in no particular order. An old version arriving late
        must not overwrite a newer one that is already in the landing bucket.

        Args:
            source_file: The file named by the queue message.

        Returns:
            SAVED if the file was written, SKIPPED if it was not needed.

        Raises:
            ClientError: If the partner or landing bucket call fails.
            RuntimeError: If the saved file's size does not match the source.
        """
        version_args = {"VersionId": source_file.version_id} if source_file.version_id else {}
        with FailureClassifier.side(FailureSide.SOURCE):
            head = self._source_s3.head_object(Bucket=self._source_bucket, Key=source_file.key, **version_args)
        source_modified = head["LastModified"]
        source_size = head["ContentLength"]

        with FailureClassifier.side(FailureSide.LANDING):
            landing_modified = self._landing_last_modified(source_file.key)
        if landing_modified is not None and landing_modified >= source_modified:
            log_event(
                logger,
                logging.INFO,
                "skip",
                key=source_file.key,
                version=source_file.version_id,
                reason="landing_has_same_or_newer",
            )
            return CopyResult.SKIPPED

        with FailureClassifier.side(FailureSide.SOURCE):
            body = self._source_s3.get_object(Bucket=self._source_bucket, Key=source_file.key, **version_args)["Body"]
        try:
            with FailureClassifier.side(FailureSide.LANDING):
                self._landing_s3.upload_fileobj(
                    body,
                    self._landing_bucket,
                    source_file.key,
                    ExtraArgs={
                        "ChecksumAlgorithm": "SHA256",
                        "Metadata": {
                            SOURCE_VERSION_METADATA: source_file.version_id or "none",
                            SOURCE_MODIFIED_METADATA: source_modified.isoformat(),
                        },
                    },
                    Config=self._transfer_config,
                )
        finally:
            body.close()

        with FailureClassifier.side(FailureSide.LANDING):
            saved_size = self._landing_s3.head_object(Bucket=self._landing_bucket, Key=source_file.key)[
                "ContentLength"
            ]
        if saved_size != source_size:
            raise RuntimeError(
                f"Saved size {saved_size} does not match source size {source_size} for {source_file.key}."
            )
        log_event(
            logger,
            logging.INFO,
            "create",
            key=source_file.key,
            version=source_file.version_id,
            bytes=source_size,
            landing_bucket=self._landing_bucket,
        )
        return CopyResult.SAVED

    def _landing_last_modified(self, key: str) -> Optional[datetime]:
        """Read the source modified time recorded on the file already in the landing bucket.

        Args:
            key: Object key.

        Returns:
            The recorded source modified time, or None if the file is not in the landing bucket or was not
            written by this consumer.

        Raises:
            ClientError: For any error other than "not found".
        """
        try:
            head = self._landing_s3.head_object(Bucket=self._landing_bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in NOT_FOUND_CODES:
                return None
            raise
        recorded = head.get("Metadata", {}).get(SOURCE_MODIFIED_METADATA)
        return datetime.fromisoformat(recorded) if recorded else None
