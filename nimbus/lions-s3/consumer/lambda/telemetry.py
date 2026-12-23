from aws_lambda_powertools import Metrics
from aws_lambda_powertools.metrics import MetricUnit

from models import RunSummary


def add_run_metrics(metrics: Metrics, summary: RunSummary) -> None:
    metrics.add_metric(name="FilesSaved", unit=MetricUnit.Count, value=summary.files_saved)
    metrics.add_metric(name="FilesSkipped", unit=MetricUnit.Count, value=summary.files_skipped)
    failures = summary.messages_failed + summary.dead_letter_checks_failed
    metrics.add_metric(name="MessagesFailed", unit=MetricUnit.Count, value=failures)
    metrics.add_metric(name="QueueDepth", unit=MetricUnit.Count, value=summary.queue_depth)
    if summary.oldest_message_age_seconds is not None:
        metrics.add_metric(
            name="MessageAgeSecondsMax", unit=MetricUnit.Seconds, value=summary.oldest_message_age_seconds
        )
    if summary.credentials_age_days is not None:
        metrics.add_metric(name="KeyAgeDays", unit=MetricUnit.NoUnit, value=summary.credentials_age_days)
