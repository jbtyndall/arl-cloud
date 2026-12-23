import unittest

import sys_path_setup
import boto3

from handler import SOURCE_S3_CLIENT_CONFIG, _requested_max_messages


class RequestCaptured(Exception):
    pass


class SourceEndpointTests(unittest.TestCase):
    def test_source_bucket_requests_use_the_regional_hostname(self):
        session = boto3.session.Session(
            aws_access_key_id="test", aws_secret_access_key="test", region_name="us-east-1"
        )
        client = session.client("s3", config=SOURCE_S3_CLIENT_CONFIG)
        requested_urls = []

        def capture(request, **kwargs):
            requested_urls.append(request.url)
            raise RequestCaptured()

        client.meta.events.register("before-send", capture)

        with self.assertRaises(RequestCaptured):
            client.head_object(Bucket="source-bucket", Key="a.zip")

        self.assertEqual(requested_urls, ["https://source-bucket.s3.us-east-1.amazonaws.com/a.zip"])


class RequestedMaxMessagesTests(unittest.TestCase):
    def test_a_scheduled_event_has_no_limit(self):
        self.assertIsNone(_requested_max_messages({"source": "aws.events"}))

    def test_a_whole_number_is_the_limit(self):
        self.assertEqual(_requested_max_messages({"max_messages": 1}), 1)

    def test_other_values_are_rejected(self):
        for value in (0, -1, "1", 1.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _requested_max_messages({"max_messages": value})


if __name__ == "__main__":
    unittest.main()
