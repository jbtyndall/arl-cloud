"""The plain-language wording for each kind of failure, and the one thing to do about it."""

from typing import Optional

KEY_REJECTED = "key_rejected"
PARTNER_UNREACHABLE = "partner_unreachable"
LANDING_DENIED = "landing_denied"


def problem_text(category: str, error: str, landing_bucket: str) -> str:
    """Explain a failure in plain language.

    Args:
        category: The category the consumer logged.
        error: The raw error text, shown only for unexpected errors.
        landing_bucket: Landing bucket name, shown when it denies a write.

    Returns:
        One or two sentences.
    """
    if category == KEY_REJECTED:
        return "The LIONS access key was rejected. It may have been rotated or deleted."
    if category == PARTNER_UNREACHABLE:
        return "The LIONS bucket could not be reached. The network or firewall may be blocking it."
    if category == LANDING_DENIED:
        return f"The file could not be written to the landing bucket {landing_bucket}."
    return f"Unexpected error: {error}"


def action_text(category: str) -> Optional[str]:
    """Say what to do about a failure.

    Args:
        category: The category the consumer logged.

    Returns:
        One short instruction, or None for an unexpected error.
    """
    if category == KEY_REJECTED:
        return "Ask the LIONS contact for a new access key."
    if category == PARTNER_UNREACHABLE:
        return "Ask NETM to check the firewall."
    if category == LANDING_DENIED:
        return "Check the landing bucket permissions."
    return None
