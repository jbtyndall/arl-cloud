from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo


def format_moment(moment: datetime, time_zone: ZoneInfo) -> str:
    local = moment.astimezone(time_zone)
    return f"{local:%b} {local.day}, {local.year}, {local.hour % 12 or 12}:{local:%M} {local:%p} {local:%Z}"


def parse_state_change_time(state_change_time: Optional[str]) -> Optional[datetime]:
    if not state_change_time:
        return None
    try:
        return datetime.fromisoformat(state_change_time)
    except ValueError:
        return None
