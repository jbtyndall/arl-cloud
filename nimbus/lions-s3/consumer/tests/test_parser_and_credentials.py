"""Tests for the event parser and the partner credentials loader."""

import contextlib
import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))

from metrics_emitter import MetricsEmitter  # noqa: E402
from partner_credentials import PartnerCredentials  # noqa: E402
from run_summary import RunSummary  # noqa: E402
from s3_event_parser import S3EventParser  # noqa: E402


class S3EventParserTests(unittest.TestCase):
    """Behavior of S3EventParser.parse."""

    def test_decodes_the_key_and_reads_the_version(self):
        body = json.dumps({"Records": [{"s3": {"object": {"key": "mda/2026/a+b%2Bc.zip", "versionId": "v9"}}}]})
        files = S3EventParser().parse(body)
        self.assertEqual(files[0].key, "mda/2026/a b+c.zip")
        self.assertEqual(files[0].version_id, "v9")

    def test_test_event_returns_no_files(self):
        self.assertEqual(S3EventParser().parse(json.dumps({"Event": "s3:TestEvent"})), [])

    def test_rejects_bad_json(self):
        with self.assertRaises(ValueError):
            S3EventParser().parse("nope")

    def test_rejects_a_message_with_no_records(self):
        with self.assertRaises(ValueError):
            S3EventParser().parse(json.dumps({"hello": "world"}))

    def test_rejects_a_record_with_no_key(self):
        with self.assertRaises(ValueError):
            S3EventParser().parse(json.dumps({"Records": [{"s3": {"object": {}}}]}))


class KeyAgeTests(unittest.TestCase):
    """How the key age is worked out and published."""

    def test_load_keeps_the_date_the_secret_was_saved(self):
        saved = datetime(2026, 12, 1, tzinfo=timezone.utc)
        client = MagicMock()
        client.get_secret_value.return_value = {
            "SecretString": json.dumps({"access_key_id": "AK", "secret_access_key": "SK"}),
            "CreatedDate": saved,
        }
        creds = PartnerCredentials.load(client, "name")
        self.assertEqual(creds.age_days(datetime(2026, 12, 11, 12, tzinfo=timezone.utc)), 10.5)

    def test_age_is_unknown_when_the_save_date_is_missing(self):
        self.assertIsNone(PartnerCredentials("AK", "SK").age_days(datetime(2026, 12, 11, tzinfo=timezone.utc)))

    def test_the_metrics_line_includes_the_key_age_only_when_known(self):
        for age, expected in ((12.345, True), (None, False)):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                MetricsEmitter("ns").emit(RunSummary(key_age_days=age))
            line = json.loads(buffer.getvalue())
            self.assertEqual("KeyAgeDays" in line, expected)
            if expected:
                self.assertEqual(line["KeyAgeDays"], 12.35)


class PartnerCredentialsTests(unittest.TestCase):
    """Behavior of PartnerCredentials.load."""

    def secrets(self, value):
        """Build a fake Secrets Manager client.

        Args:
            value: The SecretString to return.

        Returns:
            A mock client.
        """
        client = MagicMock()
        client.get_secret_value.return_value = {"SecretString": value}
        return client

    def test_loads_valid_json(self):
        creds = PartnerCredentials.load(self.secrets(json.dumps({"access_key_id": "AK", "secret_access_key": "SK"})), "name")
        self.assertEqual((creds.access_key_id, creds.secret_access_key), ("AK", "SK"))

    def test_repr_never_shows_the_key(self):
        creds = PartnerCredentials("AKIAEXAMPLE", "topsecret")
        self.assertNotIn("topsecret", repr(creds))
        self.assertNotIn("AKIAEXAMPLE", repr(creds))

    def test_empty_secret_gives_an_actionable_error(self):
        with self.assertRaisesRegex(RuntimeError, "no value"):
            PartnerCredentials.load(self.secrets(""), "name")

    def test_missing_key_is_named_without_leaking_values(self):
        with self.assertRaises(RuntimeError) as caught:
            PartnerCredentials.load(self.secrets(json.dumps({"access_key_id": "AK-VALUE"})), "name")
        self.assertIn("secret_access_key", str(caught.exception))
        self.assertNotIn("AK-VALUE", str(caught.exception))

    def test_invalid_json_does_not_echo_the_secret(self):
        with self.assertRaises(RuntimeError) as caught:
            PartnerCredentials.load(self.secrets("plain-secret-text"), "name")
        self.assertNotIn("plain-secret-text", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
