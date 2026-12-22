"""Writes each log event as one JSON object, so the alert notifier reads fields and does not guess at text."""

import json
import logging
from typing import Any


def log_event(logger: logging.Logger, level: int, action: str, **fields: Any) -> None:
    """Write one log event as a single line of JSON.

    The field `action` always comes first. The notifier in `notifier/alert_log_reader.py` reads these
    fields by name, so change a field name in both places and in the schema table in `consumer/README.md`.

    Args:
        logger: Logger to write to.
        level: Logging level, for example logging.INFO.
        action: Short name of the event, for example copy_failed.
        **fields: Other values for the event. Values that JSON cannot hold are written as text.
    """
    logger.log(level, json.dumps({"action": action, **fields}, separators=(",", ":"), default=str))
