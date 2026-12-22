"""US Eastern time without a time zone database, which Lambda does not reliably ship."""

from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

STATE_CHANGE_FORMAT = "%Y-%m-%dT%H:%M:%S.%f%z"


def nth_sunday(year: int, month: int, occurrence: int) -> int:
    """Find the date of the nth Sunday in a month.

    Args:
        year: Four-digit year.
        month: Month number, 1 to 12.
        occurrence: Which Sunday, where 1 is the first.

    Returns:
        The day of the month.
    """
    first_of_month = datetime(year, month, 1)
    days_to_first_sunday = (6 - first_of_month.weekday()) % 7
    return 1 + days_to_first_sunday + 7 * (occurrence - 1)


def to_eastern(moment_utc: datetime) -> Tuple[datetime, str]:
    """Convert an aware UTC time to US Eastern time.

    Daylight time runs from the second Sunday in March at 2 AM local to the first Sunday in November at 2 AM
    local.

    Args:
        moment_utc: A timezone-aware datetime.

    Returns:
        A tuple of the local naive datetime and the zone abbreviation, EST or EDT.
    """
    utc = moment_utc.astimezone(timezone.utc).replace(tzinfo=None)
    dst_start = datetime(utc.year, 3, nth_sunday(utc.year, 3, 2), 7)
    dst_end = datetime(utc.year, 11, nth_sunday(utc.year, 11, 1), 6)
    if dst_start <= utc < dst_end:
        return utc - timedelta(hours=4), "EDT"
    return utc - timedelta(hours=5), "EST"


def format_moment(moment: datetime) -> str:
    """Format a time for the email.

    Args:
        moment: A timezone-aware datetime.

    Returns:
        Text such as "Nov 27, 2026, 10:00 AM EST".
    """
    local, zone = to_eastern(moment)
    return f"{local.strftime('%b')} {local.day}, {local.year}, {local.strftime('%I:%M %p').lstrip('0')} {zone}"


def parse_state_change_time(state_change_time: Optional[str]) -> Optional[datetime]:
    """Parse the CloudWatch state change time.

    Args:
        state_change_time: Timestamp text such as 2026-11-27T15:00:00.000+0000, or None.

    Returns:
        An aware datetime, or None if the text is missing or not in the expected format.
    """
    if not state_change_time:
        return None
    try:
        return datetime.strptime(state_change_time, STATE_CHANGE_FORMAT)
    except ValueError:
        return None
