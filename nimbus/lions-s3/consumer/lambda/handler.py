"""Lambda entry point for the LIONS consumer."""

import logging
from datetime import datetime, timezone

import boto3
from botocore.config import Config

from consumer import Consumer
from failure_classifier import FailureClassifier
from failure_side import FailureSide
from file_copier import FileCopier
from metrics_emitter import MetricsEmitter
from partner_credentials import PartnerCredentials
from s3_event_parser import S3EventParser
from settings import Settings
from structured_log import log_event

logging.getLogger().setLevel(logging.INFO)
logger = logging.getLogger(__name__)

CLIENT_CONFIG = Config(
    retries={"max_attempts": 3, "mode": "standard"},
    connect_timeout=5,
    read_timeout=30,
)
SOURCE_S3_CONFIG = Config(
    retries={"max_attempts": 3, "mode": "standard"},
    connect_timeout=5,
    read_timeout=30,
    signature_version="s3v4",
    s3={"addressing_style": "virtual"},
)


def lambda_handler(event, context):
    """Drain the partner's queue into the landing bucket.

    The partner key is read from Secrets Manager on every run, so a rotated key needs no redeploy.

    Args:
        event: The scheduled event. Not used.
        context: Lambda context, used to see how much time is left.

    Returns:
        A dictionary of the run's counts.

    Raises:
        Exception: Any failure that stops the whole run, such as a missing secret or a rejected key. Lambda
            records it as an error, which raises the error alarm.
    """
    try:
        return _run(context)
    except Exception as error:
        log_event(logger, logging.ERROR, "run_failed", **FailureClassifier.to_log_fields(error))
        raise


def _run(context) -> dict:
    """Do one run. Split out so lambda_handler can log any failure that stops the whole run.

    Args:
        context: Lambda context, used to see how much time is left.

    Returns:
        A dictionary of the run's counts.
    """
    settings = Settings.from_environment()

    secrets = boto3.client("secretsmanager", config=CLIENT_CONFIG)
    with FailureClassifier.side(FailureSide.SECRETS):
        credentials = PartnerCredentials.load(secrets, settings.partner_secret_name)
    partner_session = boto3.session.Session(
        aws_access_key_id=credentials.access_key_id,
        aws_secret_access_key=credentials.secret_access_key,
        region_name=settings.source_region,
    )
    source_s3 = partner_session.client("s3", config=SOURCE_S3_CONFIG)
    queue = partner_session.client("sqs", config=CLIENT_CONFIG)
    landing_s3 = boto3.client("s3", config=CLIENT_CONFIG)

    consumer = Consumer(
        queue_client=queue,
        queue_url=settings.source_queue_url,
        parser=S3EventParser(),
        copier=FileCopier(source_s3, landing_s3, settings.source_bucket_name, settings.landing_bucket_name),
        worker_threads=settings.worker_threads,
        min_seconds_to_receive=settings.min_seconds_to_receive,
    )
    summary = consumer.run(lambda: context.get_remaining_time_in_millis() / 1000)
    summary.key_age_days = credentials.age_days(datetime.now(timezone.utc))
    MetricsEmitter(settings.metrics_namespace).emit(summary)
    return {
        "files_saved": summary.files_saved,
        "files_skipped": summary.files_skipped,
        "files_failed": summary.files_failed,
        "queue_depth": summary.queue_depth,
    }
