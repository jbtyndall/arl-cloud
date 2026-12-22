import json
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

import sys_path_setup
from aws_lambda_powertools import Metrics

from models import RunSummary
from s3_events import parse_s3_event
from source_credentials import SourceCredentials
from telemetry import add_run_metrics


class ParseS3EventTests(unittest.TestCase):
    def test_decodes_the_key_and_reads_the_version(self):
        body = json.dumps({"Records": [{"s3": {"object": {"key": "mda/2026/a+b%2Bc.zip", "versionId": "v9"}}}]})
        files = parse_s3_event(body)
        self.assertEqual(files[0].key, "mda/2026/a b+c.zip")
        self.assertEqual(files[0].version_id, "v9")

    def test_test_event_names_no_files(self):
        self.assertEqual(parse_s3_event(json.dumps({"Event": "s3:TestEvent"})), [])

    def test_rejects_bad_json(self):
        with self.assertRaises(ValueError):
            parse_s3_event("nope")

    def test_rejects_a_message_with_no_records(self):
        with self.assertRaises(KeyError):
            parse_s3_event(json.dumps({"hello": "world"}))

    def test_rejects_a_record_with_no_key(self):
        with self.assertRaises(KeyError):
            parse_s3_event(json.dumps({"Records": [{"s3": {"object": {}}}]}))


class CredentialsAgeTests(unittest.TestCase):
    def test_age_counts_from_the_day_the_secret_was_saved(self):
        client = MagicMock()
        client.get_secret_value.return_value = {
            "SecretString": json.dumps({"access_key_id": "AK", "secret_access_key": "SK"}),
            "CreatedDate": datetime(2026, 12, 1, tzinfo=timezone.utc),
        }
        credentials = SourceCredentials.load(client, "name")
        self.assertEqual(credentials.age_days(datetime(2026, 12, 11, 12, tzinfo=timezone.utc)), 10.5)

    def test_age_is_unknown_when_the_save_date_is_missing(self):
        credentials = SourceCredentials("AK", "SK")
        self.assertIsNone(credentials.age_days(datetime(2026, 12, 11, tzinfo=timezone.utc)))


class RunMetricsTests(unittest.TestCase):
    def published_metric_names(self, summary: RunSummary) -> set:
        metrics = Metrics(namespace="test")
        add_run_metrics(metrics, summary)
        published = metrics.serialize_metric_set()["_aws"]["CloudWatchMetrics"][0]["Metrics"]
        metrics.clear_metrics()
        return {metric["Name"] for metric in published}

    def test_credentials_age_is_published_only_when_known(self):
        self.assertIn("KeyAgeDays", self.published_metric_names(RunSummary(credentials_age_days=12.3)))
        self.assertNotIn("KeyAgeDays", self.published_metric_names(RunSummary()))

    def test_message_age_is_published_only_when_a_message_was_received(self):
        self.assertIn("MessageAgeSecondsMax", self.published_metric_names(RunSummary(oldest_message_age_seconds=5)))
        self.assertNotIn("MessageAgeSecondsMax", self.published_metric_names(RunSummary()))


class SourceCredentialsLoadTests(unittest.TestCase):
    @staticmethod
    def secrets_client_returning(secret_text: str) -> MagicMock:
        client = MagicMock()
        client.get_secret_value.return_value = {"SecretString": secret_text}
        return client

    def test_loads_valid_json(self):
        client = self.secrets_client_returning(json.dumps({"access_key_id": "AK", "secret_access_key": "SK"}))
        credentials = SourceCredentials.load(client, "name")
        self.assertEqual((credentials.access_key_id, credentials.secret_access_key), ("AK", "SK"))

    def test_repr_never_shows_the_key(self):
        credentials = SourceCredentials("AKIAEXAMPLE", "topsecret")
        self.assertNotIn("topsecret", repr(credentials))
        self.assertNotIn("AKIAEXAMPLE", repr(credentials))

    def test_empty_secret_gives_an_actionable_error(self):
        with self.assertRaisesRegex(RuntimeError, "no value"):
            SourceCredentials.load(self.secrets_client_returning(""), "name")

    def test_missing_field_is_named_without_leaking_values(self):
        client = self.secrets_client_returning(json.dumps({"access_key_id": "AK-VALUE"}))
        with self.assertRaises(RuntimeError) as caught:
            SourceCredentials.load(client, "name")
        self.assertIn("secret_access_key", str(caught.exception))
        self.assertNotIn("AK-VALUE", str(caught.exception))

    def test_invalid_json_does_not_echo_the_secret(self):
        with self.assertRaises(RuntimeError) as caught:
            SourceCredentials.load(self.secrets_client_returning("plain-secret-text"), "name")
        self.assertNotIn("plain-secret-text", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
