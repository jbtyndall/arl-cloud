"""Which system a failing call was talking to."""

from enum import Enum


class FailureSide(str, Enum):
    """The system a call was made against, used to tell a rejected partner key from a landing bucket error.

    An S3 AccessDenied error does not say which bucket refused. The copier marks each call so the error can be
    explained correctly.
    """

    SOURCE = "source"
    LANDING = "landing"
    SECRETS = "secrets"
