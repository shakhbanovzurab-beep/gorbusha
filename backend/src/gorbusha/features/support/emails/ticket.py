"""Support's mail: the acknowledgement and the reply notice (G7.2).

Both use the same short letter: the number and subject, one sentence about what happened,
and what to do next. The support page is in the cabinet, so the letter has no link that
would pick the wrong panel for a person who holds both accounts.
"""

from typing import Final

from gorbusha.core.email.templates import EmailTemplate
from gorbusha.core.i18n.locales import LOCALE_BY_CODE

BODY: Final = """
{{ e.heading(t.heading) }}
{% call e.paragraph() %}{{ t.lead }}{% endcall %}
{% call e.note() %}{{ t.note }}{% endcall %}
"""

_EN: Final[dict[str, str]] = {
    "subject": "Support · request #{number}",
    "preheader": "Request #{number}: {subject}",
    "heading": "Your request is with us",
    "lead": (
        "We received your request #{number} “{subject}” and will answer it in the "
        "support section of the cabinet."
    ),
    "note": (
        "Reply in the same request to add details. An answer usually arrives within "
        "one working day."
    ),
}
_RU: Final[dict[str, str]] = {
    "subject": "Поддержка · обращение #{number}",
    "preheader": "Обращение #{number}: {subject}",
    "heading": "Обращение принято",
    "lead": "Мы получили обращение #{number} «{subject}» и ответим в разделе поддержки кабинета.",
    "note": (
        "Ответьте в этом же обращении, чтобы добавить детали. Обычно отвечаем в "
        "течение рабочего дня."
    ),
}
_REPLY_EN: Final[dict[str, str]] = {
    "subject": "Support replied · request #{number}",
    "preheader": "An answer to request #{number}",
    "heading": "Support answered",
    "lead": (
        "There is an answer to your request #{number} “{subject}” in the support "
        "section of the cabinet."
    ),
    "note": "Open the request to read the answer and reply in the same thread.",
}
_REPLY_RU: Final[dict[str, str]] = {
    "subject": "Ответ поддержки · обращение #{number}",
    "preheader": "Ответ на обращение #{number}",
    "heading": "Поддержка ответила",
    "lead": "В разделе поддержки кабинета есть ответ на обращение #{number} «{subject}».",
    "note": "Откройте обращение, чтобы прочитать ответ и ответить в той же переписке.",
}


def _texts(russian: dict[str, str]) -> dict[str, dict[str, str]]:
    """English and Russian, and the English text for the other platform languages."""
    return {code: (russian if code == "ru" else _EN) for code in LOCALE_BY_CODE}


def _reply_texts() -> dict[str, dict[str, str]]:
    return {code: (_REPLY_RU if code == "ru" else _REPLY_EN) for code in LOCALE_BY_CODE}


ACKNOWLEDGED_KEY: Final = "support.acknowledged"
REPLIED_KEY: Final = "support.replied"

ACKNOWLEDGED: Final = EmailTemplate(key=ACKNOWLEDGED_KEY, body=BODY, texts=_texts(_RU))
REPLIED: Final = EmailTemplate(key=REPLIED_KEY, body=BODY, texts=_reply_texts())
