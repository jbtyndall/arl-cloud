import json
import logging
from typing import List

from aws_lambda_powertools import Logger


class CapturedLogs(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: List[str] = []
        self._logger = Logger()
        self.setFormatter(self._logger.registered_formatter)
        self._logger.addHandler(self)

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))

    def events(self) -> List[dict]:
        return [json.loads(line) for line in self.lines]

    def stop(self) -> None:
        self._logger.removeHandler(self)
