"""The work tools an account may switch off (ADR 0083)."""

from collections.abc import Mapping
from typing import Final

TOOL_KEYS: Final = (
    "meetings", "mail", "calendar", "kanban", "whiteboards", "files", "on_demand",
)  # fmt: skip
# Трансляция ассортимента поставщиков есть только у магазина (ADR 0125).
STORE_TOOL_KEYS: Final = frozenset({"on_demand"})
DEFAULT_TOOL_MODULES: Final = dict.fromkeys(TOOL_KEYS, False)


def normalize_tool_modules(raw: Mapping[str, object] | None) -> dict[str, bool]:
    """The full map; a tool is on only when the account turned it on (owner, 2026-12-21)."""
    if raw is None:
        return dict(DEFAULT_TOOL_MODULES)
    return {key: raw.get(key) is True for key in TOOL_KEYS}


def changed_tool_modules(
    stored: Mapping[str, object] | None, wanted: Mapping[str, object], *, store: bool
) -> dict[str, bool]:
    """The map to store: a switch the request does not name keeps its state.

    A page opened before a tool appeared sends the map without it, and saving another switch
    there must not turn the new tool off.
    """
    merged = normalize_tool_modules({**normalize_tool_modules(stored), **wanted})
    return {key: on and (store or key not in STORE_TOOL_KEYS) for key, on in merged.items()}
