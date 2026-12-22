"""Tests for FileCopier: skipping, ordering, and size verification."""

import io
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))

from copy_result import CopyResult  # noqa: E402
from file_copier import SOURCE_MODIFIED_METADATA, FileCopier  # noqa: E402
from source_file import SourceFile  # noqa: E402

SOURCE_TIME = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def not_found():
    """Build the error S3 returns for a missing object.

    Returns:
        A ClientError with code 404.
    """
    return ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")


def build_copier(landing_head, source_size=10, saved_size=10):
    """Create a FileCopier with fake S3 clients.

    Args:
        landing_head: Either a head_object response dictionary or an exception for the first landing head call.
        source_size: Size the source reports.
        saved_size: Size the landing bucket reports after the upload.

    Returns:
        A tuple of the copier, the fake source client, and the fake landing client.
    """
    source = MagicMock()
    source.head_object.return_value = {"LastModified": SOURCE_TIME, "ContentLength": source_size}
    source.get_object.return_value = {"Body": io.BytesIO(b"x" * source_size)}
    landing = MagicMock()
    landing.head_object.side_effect = [landing_head, {"ContentLength": saved_size}]
    return FileCopier(source, landing, "source-bucket", "landing-bucket"), source, landing


class FileCopierTests(unittest.TestCase):
    """Behavior of FileCopier.copy."""

    def test_saves_a_new_file_with_its_source_version_recorded(self):
        copier, _, landing = build_copier(not_found())
        result = copier.copy(SourceFile("a/b.zip", "v1"))
        self.assertIs(result, CopyResult.SAVED)
        extra = landing.upload_fileobj.call_args.kwargs["ExtraArgs"]
        self.assertEqual(extra["Metadata"]["source-version-id"], "v1")
        self.assertEqual(extra["ChecksumAlgorithm"], "SHA256")

    def test_skips_when_landing_has_the_same_version(self):
        existing = {"Metadata": {SOURCE_MODIFIED_METADATA: SOURCE_TIME.isoformat()}}
        copier, source, landing = build_copier(existing)
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v1")), CopyResult.SKIPPED)
        source.get_object.assert_not_called()
        landing.upload_fileobj.assert_not_called()

    def test_skips_an_older_version_that_arrives_late(self):
        newer = (SOURCE_TIME + timedelta(hours=1)).isoformat()
        copier, _, landing = build_copier({"Metadata": {SOURCE_MODIFIED_METADATA: newer}})
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v1")), CopyResult.SKIPPED)
        landing.upload_fileobj.assert_not_called()

    def test_overwrites_when_the_source_is_newer(self):
        older = (SOURCE_TIME - timedelta(hours=1)).isoformat()
        copier, _, landing = build_copier({"Metadata": {SOURCE_MODIFIED_METADATA: older}})
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v2")), CopyResult.SAVED)
        landing.upload_fileobj.assert_called_once()

    def test_copies_when_the_landing_file_has_no_recorded_time(self):
        copier, _, _ = build_copier({"Metadata": {}})
        self.assertIs(copier.copy(SourceFile("a/b.zip", "v1")), CopyResult.SAVED)

    def test_raises_when_the_saved_size_does_not_match(self):
        copier, _, _ = build_copier(not_found(), source_size=10, saved_size=9)
        with self.assertRaises(RuntimeError):
            copier.copy(SourceFile("a/b.zip", "v1"))

    def test_other_landing_errors_are_not_treated_as_missing(self):
        denied = ClientError({"Error": {"Code": "403", "Message": "Forbidden"}}, "HeadObject")
        copier, _, _ = build_copier(denied)
        with self.assertRaises(ClientError):
            copier.copy(SourceFile("a/b.zip", "v1"))

    def test_requests_the_exact_source_version(self):
        copier, source, _ = build_copier(not_found())
        copier.copy(SourceFile("a/b.zip", "v1"))
        self.assertEqual(source.get_object.call_args.kwargs["VersionId"], "v1")


if __name__ == "__main__":
    unittest.main()
