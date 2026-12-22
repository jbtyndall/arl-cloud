"""Tests for the event parser and the partner credentials loader."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lambda"))

from partner_credentials import PartnerCredentials  # noqa: E402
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
