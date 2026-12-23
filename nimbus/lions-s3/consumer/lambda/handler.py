from datetime import datetime, timezone

import boto3
from aws_lambda_powertools import Logger, Metrics
from botocore.config import Config

import log_events
from consumer import Consumer
from failures import FailingSystem, failure_fields, tag_failures_from
from file_copier import FileCopier
from settings import Settings
from source_credentials import SourceCredentials
from telemetry import add_run_metrics

MAX_RETRY_ATTEMPTS = 3
CONNECT_TIMEOUT_SECONDS = 5
READ_TIMEOUT_SECONDS = 30
CLIENT_CONFIG = Config(
    retries={"max_attempts": MAX_RETRY_ATTEMPTS, "mode": "standard"},
    connect_timeout=CONNECT_TIMEOUT_SECONDS,
    read_timeout=READ_TIMEOUT_SECONDS,
)
SOURCE_S3_CLIENT_CONFIG = CLIENT_CONFIG.merge(
    Config(signature_version="s3v4", s3={"addressing_style": "virtual", "us_east_1_regional_endpoint": "regional"})
)
MILLISECONDS_PER_SECOND = 1000
MAX_MESSAGES_EVENT_KEY = "max_messages"

logger = Logger()
metrics = Metrics()


@logger.inject_lambda_context
@metrics.log_metrics
def lambda_handler(event, context):
    try:
        return _run(event, context)
    except Exception as error:
        logger.error(log_events.RUN_FAILED, **failure_fields(error))
        raise


def _requested_max_messages(event: dict):
    max_messages = event.get(MAX_MESSAGES_EVENT_KEY)
    if max_messages is not None and (type(max_messages) is not int or max_messages < 1):
        raise ValueError(f"{MAX_MESSAGES_EVENT_KEY} must be a whole number of 1 or more, not {max_messages!r}.")
    return max_messages


def _run(event: dict, context) -> dict:
    max_messages = _requested_max_messages(event)
    settings = Settings.from_environment()

    secrets_client = boto3.client("secretsmanager", config=CLIENT_CONFIG)
    with tag_failures_from(FailingSystem.SECRETS):
        credentials = SourceCredentials.load(secrets_client, settings.source_secret_name)
    source_session = boto3.session.Session(
        aws_access_key_id=credentials.access_key_id,
        aws_secret_access_key=credentials.secret_access_key,
        region_name=settings.source_region,
    )

    consumer = Consumer(
        queue_client=source_session.client("sqs", config=CLIENT_CONFIG),
        queue_url=settings.source_queue_url,
        copier=FileCopier(
            source_s3=source_session.client("s3", config=SOURCE_S3_CLIENT_CONFIG),
            destination_s3=boto3.client("s3", config=CLIENT_CONFIG),
            source_bucket_name=settings.source_bucket_name,
            destination_bucket_name=settings.destination_bucket_name,
        ),
        worker_threads=settings.worker_threads,
        min_seconds_to_receive=settings.min_seconds_to_receive,
        dead_letter_receive_limit=settings.source_dead_letter_receive_limit,
        dead_letter_queue_url=settings.source_dead_letter_queue_url,
    )
    summary = consumer.run(
        lambda: context.get_remaining_time_in_millis() / MILLISECONDS_PER_SECOND, max_messages=max_messages
    )
    summary.credentials_age_days = credentials.age_days(datetime.now(timezone.utc))
    add_run_metrics(metrics, summary)
    return {
        "files_saved": summary.files_saved,
        "files_skipped": summary.files_skipped,
        "messages_failed": summary.messages_failed,
        "queue_depth": summary.queue_depth,
    }
