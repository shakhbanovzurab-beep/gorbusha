"""What a provider's error answer says of its reason, in a form that is safe to log.

An error answer may repeat a piece of the request: a moderated text, a quoted value, a key.
So the log gets only two things from it. `reason` is a machine code such as
`weight_exceeds_budget`. `detail` is the provider's own sentence, cut short, with everything
quoted and everything shaped like a key taken out; it is left out when the answer is about
the content (403) or passes on another provider's words (`metadata.raw`).
"""

import json
import re
from typing import Final

DETAIL_MAX: Final = 200
CONTENT_STATUS: Final = 403
CODE: Final = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{1,63}")
# Кавычка открывается не после буквы: апостроф в «model's» цитату не начинает.
QUOTED: Final = re.compile(r"\"[^\"]*\"|`[^`]*`|«[^»]*»|“[^”]*”|(?<!\w)'[^']*'")
SECRET: Final = re.compile(r"\b(?:sk|pk|key)[-_][\w*.-]{6,}|\bbearer\s+\S+", re.IGNORECASE)
MANDATORY_REASONING: Final = "reasoning is mandatory"


def refusal_facts(status: int, text: str) -> dict[str, str]:
    """The log fields `reason` and `detail` of an error answer; the ones it does not give are
    left out."""
    error = _object(text)
    nested = error.get("error")
    error = nested if isinstance(nested, dict) else error
    metadata = error.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    facts: dict[str, str] = {}
    reason = _code(metadata.get("reason"), error.get("code"), error.get("type"))
    if reason is not None:
        facts["reason"] = reason
    message = error.get("message")
    # Ошибка внутри ответа 200 несёт свой статус в `code`.
    about_content = CONTENT_STATUS in {status, error.get("code")}
    if isinstance(message, str) and not about_content and "raw" not in metadata:
        facts["detail"] = SECRET.sub("…", QUOTED.sub("…", message))[:DETAIL_MAX]
    return facts


def demands_reasoning(status: int, text: str) -> bool:
    """Whether the model refused because its reasoning cannot be turned off."""
    return status == 400 and MANDATORY_REASONING in text.lower()


def _object(text: str) -> dict[str, object]:
    try:
        parsed = json.loads(text)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _code(*candidates: object) -> str | None:
    """The first candidate that reads as a machine code, not as words or a number."""
    for candidate in candidates:
        if isinstance(candidate, str) and CODE.fullmatch(candidate):
            return candidate
    return None
