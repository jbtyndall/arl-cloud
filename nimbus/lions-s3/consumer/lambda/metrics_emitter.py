"""Writes CloudWatch metrics as Embedded Metric Format log lines."""

import json
import time

from run_summary import RunSummary


class MetricsEmitter:
    """Publishes run counts without calling the CloudWatch API.

    CloudWatch reads the log line and creates the metrics, so the Lambda needs no extra permission and no
    network path to a monitoring endpoint.
    """

    def __init__(self, namespace: str):
        """Create an emitter.

        Args:
            namespace: CloudWatch metric namespace.
        """
        self._namespace = namespace

    def emit(self, summary: RunSummary) -> None:
        """Print one metrics line for a finished run.

        Args:
            summary: The run's counts.
        """
        values = {
            "FilesSaved": (summary.files_saved, "Count"),
            "FilesSkipped": (summary.files_skipped, "Count"),
            "FilesFailed": (summary.files_failed, "Count"),
            "QueueDepth": (summary.queue_depth, "Count"),
        }
        if summary.max_message_age_seconds is not None:
            values["MessageAgeSecondsMax"] = (summary.max_message_age_seconds, "Seconds")
        if summary.key_age_days is not None:
            values["KeyAgeDays"] = (round(summary.key_age_days, 2), "None")

        line = {
            "_aws": {
                "Timestamp": int(time.time() * 1000),
                "CloudWatchMetrics": [
                    {
                        "Namespace": self._namespace,
                        "Dimensions": [[]],
                        "Metrics": [{"Name": name, "Unit": unit} for name, (_, unit) in values.items()],
                    }
                ],
            }
        }
        line.update({name: value for name, (value, _) in values.items()})
        print(json.dumps(line))
