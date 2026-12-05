"""The work tools an account may switch off (ADR 0083)."""

from collections.abc import Mapping
from typing import Final

TOOL_KEYS: Final = ("meetings", "mail", "calendar", "kanban", "whiteboards", "files")
DEFAULT_TOOL_MODULES: Final = dict.fromkeys(TOOL_KEYS, True)


def normalize_tool_modules(raw: Mapping[str, object] | None) -> dict[str, bool]:
    """The full six-key map; a missing key is on, as it was before the account saved a choice."""
    if raw is None:
        return dict(DEFAULT_TOOL_MODULES)
    return {key: raw.get(key) is not False for key in TOOL_KEYS}
