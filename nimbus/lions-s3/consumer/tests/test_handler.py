import unittest

import sys_path_setup
import boto3

from handler import SOURCE_S3_CLIENT_CONFIG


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


if __name__ == "__main__":
    unittest.main()
