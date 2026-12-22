from pathlib import Path
from typing import Tuple

from jinja2 import Environment, FileSystemLoader, select_autoescape

from alert_models import AlarmKind, EmailContent
from alert_settings import AlertSettings

TEMPLATE_DIRECTORY = Path(__file__).parent / "templates"
STATE_WORDS = {"ALARM": "PROBLEM", "OK": "RESOLVED", "INSUFFICIENT_DATA": "NO DATA"}
STATE_COLORS = {"ALARM": "#b42318", "OK": "#067647", "INSUFFICIENT_DATA": "#667085"}
DEFAULT_STATE_COLOR = "#667085"
FOOTER = "This message was sent automatically. Replies are not read."

templates = Environment(
    loader=FileSystemLoader(TEMPLATE_DIRECTORY),
    autoescape=select_autoescape(enabled_extensions=("html",)),
    trim_blocks=True,
    lstrip_blocks=True,
)


def build_subject(settings: AlertSettings, alarm_kind: AlarmKind, new_state: str) -> str:
    state_word = STATE_WORDS.get(new_state, new_state)
    subject_text = settings.subjects[alarm_kind].replace("{hours}", str(settings.alarm_hours.get(alarm_kind, "")))
    return f"[{state_word}] {settings.subject_prefix}: {subject_text}".replace("\r", " ").replace("\n", " ")


def render_email(subject: str, new_state: str, when: str, where: str, content: EmailContent) -> Tuple[str, str]:
    context = {
        "subject": subject,
        "title": subject.split(": ", 1)[-1],
        "state_text": STATE_WORDS.get(new_state, new_state),
        "state_color": STATE_COLORS.get(new_state, DEFAULT_STATE_COLOR),
        "when": when,
        "where": where,
        "content": content,
        "footer": FOOTER,
    }
    return templates.get_template("email.txt").render(context), templates.get_template("email.html").render(context)
