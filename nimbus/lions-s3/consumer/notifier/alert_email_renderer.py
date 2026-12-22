"""Lays out alert content as a subject, a plain-text body, and an HTML body in the style of the firewall alerts."""

import html
from typing import Tuple

from alert_email_content import AlertEmailContent
from alert_kind import AlertKind
from alert_settings import AlertSettings

STATE_WORDS = {"ALARM": "ALARM", "OK": "OK", "INSUFFICIENT_DATA": "NO DATA"}
STATE_COLORS = {"ALARM": "#b42318", "OK": "#067647", "INSUFFICIENT_DATA": "#667085"}
DEFAULT_COLOR = "#667085"
FOOTER = "Automated alert from the Nimbus LIONS file copy. Replies are not monitored."


def build_subject(settings: AlertSettings, kind: AlertKind, new_state: str) -> str:
    """Build the email subject.

    Args:
        settings: Notifier settings.
        kind: Which alarm fired.
        new_state: The alarm's new state.

    Returns:
        Text such as "[ALARM] LIONS: A file could not be copied". A {hours} placeholder in the subject setting
        is replaced with the alarm's hours.
    """
    state = STATE_WORDS.get(new_state, new_state)
    text = settings.subjects[kind].replace("{hours}", str(settings.hours.get(kind, "")))
    subject = f"[{state}] {settings.subject_prefix}: {text}"
    return subject.replace("\r", " ").replace("\n", " ")


def render_email(
    subject: str, new_state: str, transition: str, when: str, where: str, content: AlertEmailContent
) -> Tuple[str, str]:
    """Render the plain-text and HTML bodies.

    Args:
        subject: The email subject, used as the page title.
        new_state: The alarm's new state, which picks the banner color.
        transition: Text such as "OK -> ALARM".
        when: Formatted state change time.
        where: Account and Region text.
        content: What the email says.

    Returns:
        A tuple of the plain-text body and the HTML body.
    """
    state = STATE_WORDS.get(new_state, new_state)
    title = subject.split(": ", 1)[-1]
    return (
        _render_text(title, state, transition, when, where, content),
        _render_html(subject, title, state, new_state, transition, when, where, content),
    )


def _render_text(title: str, state: str, transition: str, when: str, where: str, content: AlertEmailContent) -> str:
    """Render the plain-text body.

    Args:
        title: The title line.
        state: Banner text.
        transition: State transition text.
        when: Formatted time.
        where: Account and Region text.
        content: What the email says.

    Returns:
        The body text.
    """
    lines = [f"{state}: {title}", f"{transition} | {when}", where, "", "SUMMARY", "\n\n".join(content.summary)]
    if content.section_title:
        lines += ["", content.section_title]
        for block in content.blocks:
            lines += [f"{label}: {value}" for label, value in block] + [""]
        if content.note:
            lines += [content.note, ""]
        lines += [action for action in content.actions]
    lines += ["", FOOTER]
    return "\n".join(lines)


def _render_html(
    subject: str,
    title: str,
    state: str,
    new_state: str,
    transition: str,
    when: str,
    where: str,
    content: AlertEmailContent,
) -> str:
    """Render the HTML body.

    Args:
        subject: The email subject, used as the page title.
        title: The title line.
        state: Banner text.
        new_state: The alarm's new state, which picks the banner color.
        transition: State transition text.
        when: Formatted time.
        where: Account and Region text.
        content: What the email says.

    Returns:
        The HTML document.
    """
    color = STATE_COLORS.get(new_state, DEFAULT_COLOR)
    summary_html = "".join(f'<p style="margin:0 0 12px 0;">{html.escape(text)}</p>' for text in content.summary)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:0;background-color:#f2f4f7;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f2f4f7;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #d0d5dd;font-family:Segoe UI,Arial,sans-serif;color:#101828;">
<tr><td style="background-color:{color};color:#ffffff;padding:14px 24px;font-size:14px;font-weight:bold;letter-spacing:1px;">{html.escape(state)}</td></tr>
<tr><td style="padding:24px 24px 8px 24px;font-size:20px;font-weight:bold;">{html.escape(title)}</td></tr>
<tr><td style="padding:0 24px 20px 24px;font-size:13px;color:#475467;">{html.escape(transition)} &nbsp;|&nbsp; {html.escape(when)}<br>{html.escape(where)}</td></tr>
<tr><td style="padding:0 24px 4px 24px;font-size:12px;font-weight:bold;letter-spacing:1px;color:#475467;">SUMMARY</td></tr>
<tr><td style="padding:0 24px 24px 24px;font-size:15px;line-height:22px;">{summary_html}</td></tr>
{_details_html(content)}<tr><td style="padding:14px 24px;border-top:1px solid #eaecf0;font-size:12px;color:#667085;">{html.escape(FOOTER)}</td></tr>
</table>
</td></tr></table>
</body></html>"""


def _details_html(content: AlertEmailContent) -> str:
    """Render the details section rows, or nothing for a recovery.

    Args:
        content: What the email says.

    Returns:
        HTML table rows, or an empty string.
    """
    if not content.section_title:
        return ""
    blocks = "".join(
        '<p style="margin:0 0 16px 0;">'
        + "<br>".join(f"<strong>{html.escape(label)}:</strong> {html.escape(value)}" for label, value in block)
        + "</p>"
        for block in content.blocks
    )
    note = f'<p style="margin:0 0 16px 0;">{html.escape(content.note)}</p>' if content.note else ""
    actions = "".join(
        f'<p style="margin:0 0 12px 0;"><strong>{html.escape(action)}</strong></p>' for action in content.actions
    )
    return (
        f'<tr><td style="padding:0 24px 4px 24px;font-size:12px;font-weight:bold;letter-spacing:1px;color:#475467;">'
        f"{html.escape(content.section_title)}</td></tr>\n"
        f'<tr><td style="padding:0 24px 24px 24px;font-size:15px;line-height:22px;">{blocks}{note}{actions}</td></tr>\n'
    )
