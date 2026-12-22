"""The words in one alert email, before they are laid out as text or HTML."""

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class AlertEmailContent:
    """What an alert email says.

    Attributes:
        summary: Paragraphs under the SUMMARY heading.
        section_title: Heading for the details, for example FILES THAT FAILED. Empty for a recovery.
        blocks: Groups of label and value rows. Each group is one file or one status list.
        note: A line after the blocks, for example "and 3 more". Empty if none.
        actions: Instructions shown in bold. The email shows only the ones that match what was found.
    """

    summary: List[str]
    section_title: str = ""
    blocks: List[List[Tuple[str, str]]] = field(default_factory=list)
    note: str = ""
    actions: List[str] = field(default_factory=list)
