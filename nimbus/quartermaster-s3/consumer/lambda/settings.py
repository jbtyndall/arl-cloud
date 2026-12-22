"""Runtime settings for the Quartermaster consumer, read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Everything the consumer needs to know, set by the CloudFormation stack.

    Attributes:
        source_queue_url: URL of the partner's SQS queue.
        source_bucket_name: Name of the partner's delivery bucket.
        source_region: Region of the partner's queue and bucket.
        partner_secret_name: Secrets Manager secret that holds the partner access key.
        landing_bucket_name: Nimbus bucket that receives the files.
        worker_threads: Files copied in parallel inside one run.
        min_seconds_to_receive: A new batch is received only if at least this many seconds remain.
        metrics_namespace: CloudWatch namespace for the metrics the consumer logs.
    """

    source_queue_url: str
    source_bucket_name: str
    source_region: str
    partner_secret_name: str
    landing_bucket_name: str
    worker_threads: int
    min_seconds_to_receive: int
    metrics_namespace: str

    @classmethod
    def from_environment(cls) -> "Settings":
        """Build settings from environment variables.

        Returns:
            A populated Settings object.

        Raises:
            RuntimeError: If a required variable is missing or a number is not a number.
        """
        return cls(
            source_queue_url=_required("SOURCE_QUEUE_URL"),
            source_bucket_name=_required("SOURCE_BUCKET_NAME"),
            source_region=_required("SOURCE_REGION"),
            partner_secret_name=_required("PARTNER_SECRET_NAME"),
            landing_bucket_name=_required("LANDING_BUCKET_NAME"),
            worker_threads=_required_int("WORKER_THREADS"),
            min_seconds_to_receive=_required_int("MIN_SECONDS_TO_RECEIVE"),
            metrics_namespace=_required("METRICS_NAMESPACE"),
        )


def _required(name: str) -> str:
    """Read a required environment variable.

    Args:
        name: Variable name.

    Returns:
        The variable's value.

    Raises:
        RuntimeError: If the variable is missing or empty.
    """
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Environment variable {name} is not set. The CloudFormation stack should set it.")
    return value


def _required_int(name: str) -> int:
    """Read a required environment variable as an integer.

    Args:
        name: Variable name.

    Returns:
        The variable's value as an integer.

    Raises:
        RuntimeError: If the variable is missing or is not a whole number.
    """
    raw = _required(name)
    try:
        return int(raw)
    except ValueError as error:
        raise RuntimeError(f"Environment variable {name} must be a whole number, got '{raw}'.") from error
