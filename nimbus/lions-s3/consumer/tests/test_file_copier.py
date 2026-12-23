import io
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import sys_path_setup
from botocore.exceptions import ClientError

from file_copier import SOURCE_MODIFIED_METADATA_KEY, SOURCE_VERSION_METADATA_KEY, FileCopier
from models import CopyResult, SourceFile
from source_file_missing_error import SourceFileMissingError

SOURCE_MODIFIED_AT = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def not_found() -> ClientError:
    return ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")


def build_copier(destination_head, source_size=10, saved_size=10):
    source = MagicMock()
    source.head_object.return_value = {"LastModified": SOURCE_MODIFIED_AT, "ContentLength": source_size}
    source.get_object.return_value = {"Body": io.BytesIO(b"x" * source_size)}
    destination = MagicMock()
    destination.head_object.side_effect = [destination_head, {"ContentLength": saved_size}]
    return FileCopier(source, destination, "source-bucket", "destination-bucket"), source, destination


def destination_modified_at(moment: datetime) -> dict:
    return {"Metadata": {SOURCE_MODIFIED_METADATA_KEY: moment.isoformat()}}


class FileCopierTests(unittest.TestCase):
    def test_saves_a_new_file_with_its_source_version_recorded(self):
        copier, _, destination = build_copier(not_found())
        result = copier.copy(SourceFile("a/b.zip", "v1"))
        self.assertIs(result, CopyResult.SAVED)
        extra_arguments = destination.upload_fileobj.call_args.kwargs["ExtraArgs"]
        self.assertEqual(extra_arguments["Metadata"][SOURCE_VERSION_METADATA_KEY], "v1")
        self.assertEqual(extra_arguments["ChecksumAlgorithm"], "SHA256")

    def test_records_no_version_when_the_event_has_none(self):
        copier, _, destination = build_copier(not_found())
        copier.copy(SourceFile("a/b.zip", None))
        metadata = destination.upload_fileobj.call_args.kwargs["ExtraArgs"]["Metadata"]
        self.assertNotIn(SOURCE_VERSION_METADATA_KEY, metadata)

    def test_skips_when_the_destination_has_the_same_version(self):
        copier, source, destination = build_copier(destination_modified_at(SOURCE_MODIFIED_AT))
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v1")), CopyResult.SKIPPED)
        source.get_object.assert_not_called()
        destination.upload_fileobj.assert_not_called()

    def test_skips_an_older_version_that_arrives_late(self):
        copier, _, destination = build_copier(destination_modified_at(SOURCE_MODIFIED_AT + timedelta(hours=1)))
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v1")), CopyResult.SKIPPED)
        destination.upload_fileobj.assert_not_called()

    def test_overwrites_when_the_source_is_newer(self):
        copier, _, destination = build_copier(destination_modified_at(SOURCE_MODIFIED_AT - timedelta(hours=1)))
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v2")), CopyResult.SAVED)
        destination.upload_fileobj.assert_called_once()

    def test_copies_when_the_destination_file_has_no_recorded_time(self):
        copier, _, _ = build_copier({"Metadata": {}})
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v1")), CopyResult.SAVED)

    def test_raises_when_the_saved_size_does_not_match(self):
        copier, _, _ = build_copier(not_found(), source_size=10, saved_size=9)
        with self.assertRaises(RuntimeError):
            copier.copy(SourceFile("a/b.zip", "v1"))

    def test_other_destination_errors_are_not_treated_as_missing(self):
        forbidden = ClientError({"Error": {"Code": "403", "Message": "Forbidden"}}, "HeadObject")
        copier, _, _ = build_copier(forbidden)
        with self.assertRaises(ClientError):
            copier.copy(SourceFile("a/b.zip", "v1"))

    def test_requests_the_exact_source_version(self):
        copier, source, _ = build_copier(not_found())
        copier.copy(SourceFile("a/b.zip", "v1"))
        self.assertEqual(source.get_object.call_args.kwargs["VersionId"], "v1")


class MissingSourceFileTests(unittest.TestCase):
    def copier_with_source_errors(self, get_code):
        source = MagicMock()
        source.head_object.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")
        source.get_object.side_effect = ClientError({"Error": {"Code": get_code}}, "GetObject")
        return FileCopier(source, MagicMock(), "source-bucket", "destination-bucket")

    def test_a_missing_key_or_version_is_reported_as_missing(self):
        for code in ("NoSuchKey", "NoSuchVersion"):
            with self.subTest(code=code), self.assertRaises(SourceFileMissingError):
                self.copier_with_source_errors(code).copy(SourceFile("a.zip", "v1"))

    def test_a_missing_bucket_or_a_denied_read_is_not_reported_as_missing(self):
        for code in ("NoSuchBucket", "AccessDenied"):
            with self.subTest(code=code), self.assertRaises(ClientError):
                self.copier_with_source_errors(code).copy(SourceFile("a.zip", "v1"))


if __name__ == "__main__":
    unittest.main()
