"""Every tool call and built-in reasoning step has words in the cabinet's 16 languages."""

import json
from pathlib import Path
from typing import Final

from gorbusha.composition.features import FEATURES
from gorbusha.core.agent_tools.previews import LANGUAGES
from gorbusha.features.agent.domain.stream import Activity

MESSAGES: Final = Path(__file__).parents[4] / "frontend" / "src" / "i18n" / "messages"
TOOLS: Final = frozenset(spec.name for feature in FEATURES for spec in feature.agent_tools)
# Снятые инструменты: их шаги стоят в сохранённых ответах, и человек по-прежнему их читает.
RETIRED: Final = frozenset({"analytics.breakdown", "core.plan", "core.delegate"})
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
        assert not (TOOLS | RETIRED) - labels, (language, sorted((TOOLS | RETIRED) - labels))
        assert not labels - TOOLS - RETIRED, (language, sorted(labels - TOOLS - RETIRED))


def test_a_retired_tool_is_gone() -> None:
    assert not RETIRED & TOOLS


def test_every_activity_and_special_step_has_words_in_every_language() -> None:
    for language in sorted(LANGUAGES):
        labels = _labels(language, "leoActions")
        assert labels >= ACTIVITIES, (language, sorted(ACTIVITIES - labels))
        assert labels >= SPECIAL, (language, sorted(SPECIAL - labels))
