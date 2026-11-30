"""Complaint mail: one short letter for every step of a complaint (moderation plan)."""

from typing import Final

from gorbusha.core.email.templates import EmailTemplate
from gorbusha.core.i18n.locales import LOCALE_BY_CODE

BODY: Final = """
{{ e.heading(t.heading) }}
{% call e.paragraph() %}{{ t.lead }}{% endcall %}
{% call e.note() %}{{ t.note }}{% endcall %}
"""

_TEXT: Final = {
    "subject": "Обращение {reference}",
    "preheader": "{reference}: {heading}",
    "heading": "{heading}",
    "lead": "{lead}",
    "note": "{note}",
}
_EN: Final = {
    "subject": "Complaint {reference}",
    "preheader": "{reference}: {heading}",
    "heading": "{heading}",
    "lead": "{lead}",
    "note": "{note}",
}


def _texts() -> dict[str, dict[str, str]]:
    return {code: (_TEXT if code == "ru" else _EN) for code in LOCALE_BY_CODE}


KEY: Final = "complaints.notice"
NOTICE: Final = EmailTemplate(key=KEY, body=BODY, texts=_texts())
