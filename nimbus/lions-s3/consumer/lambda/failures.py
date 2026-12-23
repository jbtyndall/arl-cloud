import re
from contextlib import contextmanager
from enum import Enum
from typing import Dict, Iterator, Optional

from botocore.exceptions import ClientError, ConnectionError as BotocoreConnectionError, HTTPClientError

from source_file_missing_error import SourceFileMissingError

MAX_ERROR_TEXT_LENGTH = 500
FAILING_SYSTEM_ATTRIBUTE = "failing_system"
UPLOAD_WRAPPED_ERROR_CODE_PATTERN = re.compile(r"An error occurred \((\w+)\)")
HEAD_REQUEST_FORBIDDEN_CODE = "403"

SOURCE_KEY_REJECTED_CODES = {
    "InvalidAccessKeyId",
    "SignatureDoesNotMatch",
    "InvalidClientTokenId",
    "UnrecognizedClientException",
    "ExpiredToken",
    "InvalidToken",
    "AuthFailure",
    HEAD_REQUEST_FORBIDDEN_CODE,
}
DESTINATION_DENIED_CODES = {"AccessDenied", "AllAccessDisabled", HEAD_REQUEST_FORBIDDEN_CODE}
NETWORK_ERRORS = (BotocoreConnectionError, HTTPClientError)


class FailureCategory(str, Enum):
    SOURCE_KEY_REJECTED = "source_key_rejected"
    SOURCE_UNREACHABLE = "source_unreachable"
    DESTINATION_DENIED = "destination_denied"
    SOURCE_FILE_MISSING = "source_file_missing"
    OTHER = "other"


class FailingSystem(str, Enum):
    SOURCE = "source"
    DESTINATION = "destination"
    SECRETS = "secrets"


@contextmanager
def tag_failures_from(system: FailingSystem) -> Iterator[None]:
    try:
        yield
    except Exception as error:
        if getattr(error, FAILING_SYSTEM_ATTRIBUTE, None) is None:
            setattr(error, FAILING_SYSTEM_ATTRIBUTE, system)
        raise


def classify(error: BaseException) -> FailureCategory:
    if isinstance(error, SourceFileMissingError):
        return FailureCategory.SOURCE_FILE_MISSING
    system = getattr(error, FAILING_SYSTEM_ATTRIBUTE, None)
    code = _error_code(error)
    if system == FailingSystem.SECRETS:
        return FailureCategory.OTHER
    if system == FailingSystem.DESTINATION:
        return FailureCategory.DESTINATION_DENIED if code in DESTINATION_DENIED_CODES else FailureCategory.OTHER
    if isinstance(error, NETWORK_ERRORS):
        return FailureCategory.SOURCE_UNREACHABLE
    if code in SOURCE_KEY_REJECTED_CODES:
        return FailureCategory.SOURCE_KEY_REJECTED
    return FailureCategory.OTHER


def failure_fields(error: BaseException) -> Dict[str, str]:
    error_text = f"{type(error).__name__}: {error}"
    return {"category": classify(error).value, "error": error_text[:MAX_ERROR_TEXT_LENGTH]}


def _error_code(error: BaseException) -> Optional[str]:
    if isinstance(error, ClientError):
        return error.response.get("Error", {}).get("Code")
    match = UPLOAD_WRAPPED_ERROR_CODE_PATTERN.search(str(error))
    return match.group(1) if match else None
