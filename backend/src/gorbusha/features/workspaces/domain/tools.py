"""The work tools an account may switch off (ADR 0083)."""

from collections.abc import Mapping
from typing import Final

TOOL_KEYS: Final = ("meetings", "mail", "calendar", "kanban", "whiteboards", "files")
DEFAULT_TOOL_MODULES: Final = dict.fromkeys(TOOL_KEYS, False)


def normalize_tool_modules(raw: Mapping[str, object] | None) -> dict[str, bool]:
    """The full six-key map; a tool is on only when the account turned it on (owner, 2026-12-21)."""
    if raw is None:
        return dict(DEFAULT_TOOL_MODULES)
    return {key: raw.get(key) is True for key in TOOL_KEYS}
