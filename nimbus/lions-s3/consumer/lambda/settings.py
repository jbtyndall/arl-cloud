import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    source_queue_url: str
    source_bucket_name: str
    source_region: str
    source_secret_name: str
    source_dead_letter_receive_limit: int
    destination_bucket_name: str
    worker_threads: int
    min_seconds_to_receive: int
    source_dead_letter_queue_url: str

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            source_queue_url=os.environ["SOURCE_QUEUE_URL"],
            source_bucket_name=os.environ["SOURCE_BUCKET_NAME"],
            source_region=os.environ["SOURCE_REGION"],
            source_secret_name=os.environ["SOURCE_SECRET_NAME"],
            source_dead_letter_receive_limit=int(os.environ["SOURCE_DEAD_LETTER_RECEIVE_LIMIT"]),
            destination_bucket_name=os.environ["DESTINATION_BUCKET_NAME"],
            worker_threads=int(os.environ["WORKER_THREADS"]),
            min_seconds_to_receive=int(os.environ["MIN_SECONDS_TO_RECEIVE"]),
            source_dead_letter_queue_url=os.environ["SOURCE_DEAD_LETTER_QUEUE_URL"],
        )
