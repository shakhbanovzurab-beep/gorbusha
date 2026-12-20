"""Every tool call and built-in reasoning step has words in the cabinet's 16 languages."""

import json
from pathlib import Path
from typing import Final

from gorbusha.composition.features import FEATURES
from gorbusha.core.agent_tools.previews import LANGUAGES
from gorbusha.features.agent.domain.stream import Activity

MESSAGES: Final = Path(__file__).parents[4] / "frontend" / "src" / "i18n" / "messages"
TOOLS: Final = frozenset(spec.name for feature in FEATURES for spec in feature.agent_tools)
ACTIVITIES: Final = frozenset(activity.value for activity in Activity)
# Особые подписи `step-labels.ts`: действия категорий и массовое удаление (вложены в `inventory`).
SPECIAL: Final = frozenset(
    {
        "inventory.create_category",
        "inventory.rename_category",
        "inventory.reparent_category",
        "inventory.move_products",
        "inventory.category_markup",
        "inventory.category_stock",
        "inventory.delete_categories",
    }
)


def _labels(language: str, namespace: str) -> set[str]:
    raw = json.loads((MESSAGES / language / f"{namespace}.json").read_text("utf-8"))
    return {
        f"{group}.{name}" if isinstance(entries, dict) else name
        for group, entries in raw.items()
        for name in (entries if isinstance(entries, dict) else [group])
    }


def test_every_tool_has_a_step_label_in_every_language() -> None:
    for language in sorted(LANGUAGES):
        labels = _labels(language, "leoActionsTools")
        assert labels == TOOLS, (language, sorted(TOOLS - labels), sorted(labels - TOOLS))


def test_every_activity_and_special_step_has_words_in_every_language() -> None:
    for language in sorted(LANGUAGES):
        labels = _labels(language, "leoActions")
        assert labels >= ACTIVITIES, (language, sorted(ACTIVITIES - labels))
        assert labels >= SPECIAL, (language, sorted(SPECIAL - labels))
