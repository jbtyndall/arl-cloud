import json
from typing import List
from urllib.parse import unquote_plus

from aws_lambda_powertools.utilities.data_classes import S3Event

from models import SourceFile

S3_TEST_EVENT_NAME = "s3:TestEvent"


def parse_s3_event(message_body: str) -> List[SourceFile]:
    event = json.loads(message_body)
    if event.get("Event") == S3_TEST_EVENT_NAME:
        return []
    return [
        SourceFile(key=unquote_plus(record.s3.get_object.key), version_id=record.s3.get_object.version_id)
        for record in S3Event(event).records
    ]
