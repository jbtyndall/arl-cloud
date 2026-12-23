from datetime import datetime
from typing import Optional

from aws_lambda_powertools import Logger
from boto3.s3.transfer import TransferConfig
from botocore.exceptions import ClientError

import log_events
from failures import FailingSystem, tag_failures_from
from models import CopyResult, SourceFile
from source_file_missing_error import SourceFileMissingError

SOURCE_VERSION_METADATA_KEY = "source-version-id"
SOURCE_MODIFIED_METADATA_KEY = "source-last-modified"
NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}
MISSING_SOURCE_CODES = {"NoSuchKey", "NoSuchVersion"}
CHECKSUM_ALGORITHM = "SHA256"
SKIP_REASON_DESTINATION_IS_CURRENT = "destination_has_same_or_newer"

logger = Logger()


class FileCopier:
    def __init__(self, source_s3, destination_s3, source_bucket_name: str, destination_bucket_name: str):
        self._source_s3 = source_s3
        self._destination_s3 = destination_s3
        self._source_bucket_name = source_bucket_name
        self._destination_bucket_name = destination_bucket_name
        self._transfer_config = TransferConfig(use_threads=False)

    def copy(self, source_file: SourceFile) -> CopyResult:
        version_arguments = {"VersionId": source_file.version_id} if source_file.version_id else {}
        with tag_failures_from(FailingSystem.SOURCE):
            source_head = self._source_head(source_file, version_arguments)
        source_modified = source_head["LastModified"]
        source_size = source_head["ContentLength"]

        with tag_failures_from(FailingSystem.DESTINATION):
            destination_modified = self._destination_source_modified(source_file.key)
        if destination_modified is not None and destination_modified >= source_modified:
            logger.info(
                log_events.FILE_SKIPPED,
                key=source_file.key,
                version=source_file.version_id,
                reason=SKIP_REASON_DESTINATION_IS_CURRENT,
            )
            return CopyResult.SKIPPED

        with tag_failures_from(FailingSystem.SOURCE):
            body = self._source_s3.get_object(
                Bucket=self._source_bucket_name, Key=source_file.key, **version_arguments
            )["Body"]
        try:
            with tag_failures_from(FailingSystem.DESTINATION):
                self._destination_s3.upload_fileobj(
                    body,
                    self._destination_bucket_name,
                    source_file.key,
                    ExtraArgs={
                        "ChecksumAlgorithm": CHECKSUM_ALGORITHM,
                        "Metadata": self._metadata(source_file, source_modified),
                    },
                    Config=self._transfer_config,
                )
        finally:
            body.close()

        with tag_failures_from(FailingSystem.DESTINATION):
            saved_size = self._destination_s3.head_object(
                Bucket=self._destination_bucket_name, Key=source_file.key
            )["ContentLength"]
        if saved_size != source_size:
            raise RuntimeError(
                f"Saved size {saved_size} does not match source size {source_size} for {source_file.key}."
            )
        logger.info(
            log_events.FILE_SAVED,
            key=source_file.key,
            version=source_file.version_id,
            bytes=source_size,
            destination_bucket=self._destination_bucket_name,
        )
        return CopyResult.SAVED

    def _source_head(self, source_file: SourceFile, version_arguments: dict) -> dict:
        try:
            return self._source_s3.head_object(
                Bucket=self._source_bucket_name, Key=source_file.key, **version_arguments
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in NOT_FOUND_CODES:
                self._raise_if_source_file_missing(source_file, version_arguments)
            raise

    def _raise_if_source_file_missing(self, source_file: SourceFile, version_arguments: dict) -> None:
        try:
            self._source_s3.get_object(Bucket=self._source_bucket_name, Key=source_file.key, **version_arguments)[
                "Body"
            ].close()
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in MISSING_SOURCE_CODES:
                raise SourceFileMissingError(f"The source no longer has {source_file.key}.") from error
            raise

    @staticmethod
    def _metadata(source_file: SourceFile, source_modified: datetime) -> dict:
        metadata = {SOURCE_MODIFIED_METADATA_KEY: source_modified.isoformat()}
        if source_file.version_id:
            metadata[SOURCE_VERSION_METADATA_KEY] = source_file.version_id
        return metadata

    def _destination_source_modified(self, key: str) -> Optional[datetime]:
        try:
            head = self._destination_s3.head_object(Bucket=self._destination_bucket_name, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in NOT_FOUND_CODES:
                return None
            raise
        recorded = head.get("Metadata", {}).get(SOURCE_MODIFIED_METADATA_KEY)
        return datetime.fromisoformat(recorded) if recorded else None
