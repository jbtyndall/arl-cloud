"""Sorts an exception into a reason the alert email can explain."""

import re
from contextlib import contextmanager
from typing import Dict, Iterator, Optional

from botocore.exceptions import ClientError, ConnectionError as BotocoreConnectionError, HTTPClientError

from failure_category import FailureCategory
from failure_side import FailureSide

SIDE_ATTRIBUTE = "failed_side"
MAX_ERROR_TEXT_LENGTH = 500
ERROR_CODE_PATTERN = re.compile(r"An error occurred \((\w+)\)")
KEY_REJECTED_CODES = {
    "InvalidAccessKeyId",
    "SignatureDoesNotMatch",
    "InvalidClientTokenId",
    "UnrecognizedClientException",
    "ExpiredToken",
    "InvalidToken",
    "AuthFailure",
    "AccessDenied",
    "AccessDeniedException",
    "403",
}
LANDING_DENIED_CODES = {"AccessDenied", "AllAccessDisabled", "403"}
NETWORK_ERRORS = (BotocoreConnectionError, HTTPClientError)


class FailureClassifier:
    """Decides why a call failed. All methods are static."""

    @staticmethod
    @contextmanager
    def side(side: FailureSide) -> Iterator[None]:
        """Mark any exception raised inside the block with the system it was talking to.

        The exception is re-raised unchanged, so callers still see the original type.

        Args:
            side: The system the calls in the block go to.

        Yields:
            Nothing.
        """
        try:
            yield
        except Exception as error:
            if getattr(error, SIDE_ATTRIBUTE, None) is None:
                setattr(error, SIDE_ATTRIBUTE, side)
            raise

    @staticmethod
    def classify(error: BaseException) -> FailureCategory:
        """Pick the reason for an exception.

        Args:
            error: The exception, ideally marked by side().

        Returns:
            The category. OTHER means the email shows the raw error text.
        """
        side = getattr(error, SIDE_ATTRIBUTE, None)
        code = FailureClassifier._error_code(error)
        if side == FailureSide.SECRETS:
            return FailureCategory.OTHER
        if side == FailureSide.LANDING:
            return FailureCategory.LANDING_DENIED if code in LANDING_DENIED_CODES else FailureCategory.OTHER
        if isinstance(error, NETWORK_ERRORS):
            return FailureCategory.PARTNER_UNREACHABLE
        if code in KEY_REJECTED_CODES:
            return FailureCategory.KEY_REJECTED
        return FailureCategory.OTHER

    @staticmethod
    def to_log_fields(error: BaseException) -> Dict[str, str]:
        """Build the fields written to the log for a failure.

        Args:
            error: The exception.

        Returns:
            A dictionary with the category value and the error text, shortened to a safe length.
        """
        text = f"{type(error).__name__}: {error}"
        return {"category": FailureClassifier.classify(error).value, "error": text[:MAX_ERROR_TEXT_LENGTH]}

    @staticmethod
    def _error_code(error: BaseException) -> Optional[str]:
        """Find the AWS error code in an exception.

        Args:
            error: The exception.

        Returns:
            The code, for example AccessDenied, or None if there is none. S3 uploads wrap the code in text.
        """
        if isinstance(error, ClientError):
            return error.response.get("Error", {}).get("Code")
        match = ERROR_CODE_PATTERN.search(str(error))
        return match.group(1) if match else None
