"""Turns a queue message body (a plain S3 event notification) into the files it names."""

import json
from typing import List
from urllib.parse import unquote_plus

from source_file import SourceFile


class S3EventParser:
    """Parses S3 event notifications delivered through the partner's queue."""

    def parse(self, body: str) -> List[SourceFile]:
        """Extract the files named in a message.

        Args:
            body: The SQS message body.

        Returns:
            The files in the message. An empty list for an s3:TestEvent, which should simply be deleted.

        Raises:
            ValueError: If the body is not JSON or has no usable Records.
        """
        try:
            event = json.loads(body)
        except json.JSONDecodeError as error:
            raise ValueError("Message body is not valid JSON.") from error

        if event.get("Event") == "s3:TestEvent":
            return []

        records = event.get("Records")
        if not isinstance(records, list) or not records:
            raise ValueError("Message has no Records list and is not an s3:TestEvent.")

        files = []
        for record in records:
            try:
                s3_object = record["s3"]["object"]
                key = unquote_plus(s3_object["key"])
            except (KeyError, TypeError) as error:
                raise ValueError("A record is missing s3.object.key.") from error
            files.append(SourceFile(key=key, version_id=s3_object.get("versionId")))
        return files
