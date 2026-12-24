"""Registry of text a language model reads (CLAUDE.md, "Prompts and model-facing text").

It covers everything a model sees: system instructions, names and descriptions of tools
and their parameters, enum values, tool results, error texts returned to a model, service
markers in a thread, MCP server instructions, prompts of auxiliary models. A slice registers
a new source in the same commit that adds it; unregistered text is not protected.

`collect` returns the objects as they are: strings, mappings and lists (tool schemas),
enums, Pydantic models (a class stands for its JSON schema, an instance for its data).
`allowed_literals` holds only legitimate non-English values such as language endonyms,
never instructions.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from gorbusha.composition.features import FEATURES
from gorbusha.core.agent_tools.results import TOOL_ERROR_TEXTS, ToolErrorCode
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.ai.errors import MODEL_TEXTS
from gorbusha.features.agent.application.surface_digest import SUBJECT_TEXTS
from gorbusha.features.agent.application.thinking import THINK_LONGER_NOTE
from gorbusha.features.agent.domain.cabinet_pages import CABINET_PAGES
from gorbusha.features.agent.domain.context import CONTEXT_TEXTS
from gorbusha.features.agent.infrastructure.autonomy_prompts import AUTONOMY_TEXTS
from gorbusha.features.agent.infrastructure.eval_prompts import JUDGE_TEXTS
from gorbusha.features.agent.infrastructure.prompts import PROMPT_TEXTS as AGENT_PROMPTS
from gorbusha.features.agent.infrastructure.system_map import SYSTEM_MAP, SYSTEM_MAP_TEXTS
from gorbusha.features.agent.infrastructure.voice_prompts import VOICE_PROMPT_TEXTS
from gorbusha.features.analytics.channels.agent_query_tables import all_handbook_texts
from gorbusha.features.analytics.channels.chart_defaults import CHART_HINTS, HINT
from gorbusha.features.capture.infrastructure.voice_texts import VOICE_TEXTS
from gorbusha.features.catalog.infrastructure.price_intake.mapping_prompt import (
    PROMPT_TEXTS as PRICE_MAPPING_TEXTS,
)
from gorbusha.features.catalog.infrastructure.price_intake.mapping_prompt import mapping_schema
from gorbusha.features.catalog.infrastructure.price_intake.text_prompt import (
    PROMPT_TEXTS as PRICE_TEXT_TEXTS,
)
from gorbusha.features.catalog.infrastructure.price_intake.text_prompt import extraction_schema
from gorbusha.features.decisions.domain.policies import policy_wording
from gorbusha.features.decisions.infrastructure.generation_texts import generation_texts
from gorbusha.features.inventory.channels.agent_taxonomy_tools import TAXONOMY_TEXTS
from gorbusha.features.inventory.infrastructure.category_prompt import (
    PROMPT_TEXTS as CATEGORY_TEXTS,
)
from gorbusha.features.inventory.infrastructure.category_prompt import placement_schema
from gorbusha.features.mail.infrastructure.leo_prompts import PROMPT_TEXTS as MAIL_PROMPTS
from gorbusha.features.memory.infrastructure.embeddings import EMBEDDING_TEXTS
from gorbusha.features.memory.infrastructure.extraction_prompts import EXTRACTION_TEXTS
from gorbusha.features.memory.infrastructure.summary_prompts import SUMMARY_TEXTS
from gorbusha.features.notes.infrastructure.prompts import PROMPT_TEXTS as NOTES_PROMPTS
from gorbusha.features.studio.domain.platform_layer import PLATFORM_TEXTS


@dataclass(frozen=True, slots=True)
class ModelFacingSource:
    """One source of model-facing text and the slice that owns it."""

    owner: str
    name: str
    collect: Callable[[], Iterable[object]]
    allowed_literals: frozenset[str] = field(default_factory=frozenset)


def ai_failure_texts() -> Iterable[object]:
    """What a model reads when its call through the AI port failed."""
    return MODEL_TEXTS.values()


def tool_error_texts() -> Iterable[object]:
    """What a model reads when a tool call failed: the codes and their texts."""
    return [ToolErrorCode, *TOOL_ERROR_TEXTS.values()]


def tool_spec_texts(specs: Iterable[ToolSpec[Any, Any]]) -> Iterable[object]:
    """What a model reads of each tool: name, description, and both schemas with their
    field descriptions and enum values (a model class stands for its JSON schema)."""
    for spec in specs:
        yield from (spec.name, spec.description, spec.input, spec.output)


def slice_tool_sources() -> tuple[ModelFacingSource, ...]:
    """The agent tools every listed slice declares, one source per slice."""
    return tuple(
        ModelFacingSource(
            owner=feature.name,
            name="agent tools",
            collect=partial(tool_spec_texts, feature.agent_tools),
        )
        for feature in FEATURES
        if feature.agent_tools
    )


MODEL_FACING_SOURCES: tuple[ModelFacingSource, ...] = (
    ModelFacingSource(owner="core.ai", name="failure texts", collect=ai_failure_texts),
    ModelFacingSource(owner="core.agent_tools", name="error texts", collect=tool_error_texts),
    ModelFacingSource(owner="notes", name="notes prompts", collect=lambda: NOTES_PROMPTS),
    ModelFacingSource(owner="mail", name="Leo in Mail", collect=lambda: MAIL_PROMPTS),
    ModelFacingSource(owner="agent", name="Leo's policy", collect=lambda: AGENT_PROMPTS),
    ModelFacingSource(
        owner="agent", name="Leo's system map", collect=lambda: (SYSTEM_MAP, *SYSTEM_MAP_TEXTS)
    ),
    ModelFacingSource(owner="agent", name="Leo's voice", collect=lambda: VOICE_PROMPT_TEXTS),
    ModelFacingSource(owner="agent", name="Leo's own changes", collect=lambda: AUTONOMY_TEXTS),
    ModelFacingSource(
        owner="agent", name="the think-longer note", collect=lambda: (THINK_LONGER_NOTE,)
    ),
    ModelFacingSource(
        owner="analytics", name="chart fixes", collect=lambda: (*CHART_HINTS.values(), HINT)
    ),
    ModelFacingSource(owner="analytics", name="analytics handbook", collect=all_handbook_texts),
    ModelFacingSource(owner="capture", name="voice tool failure", collect=lambda: VOICE_TEXTS),
    ModelFacingSource(owner="agent", name="Leo's context", collect=lambda: CONTEXT_TEXTS),
    ModelFacingSource(owner="agent", name="Leo's page subjects", collect=lambda: SUBJECT_TEXTS),
    ModelFacingSource(
        owner="agent", name="the cabinet's pages", collect=lambda: [dict(CABINET_PAGES)]
    ),
    ModelFacingSource(owner="agent", name="the evaluation's judge", collect=lambda: JUDGE_TEXTS),
    ModelFacingSource(owner="catalog", name="price mapping", collect=lambda: PRICE_MAPPING_TEXTS),
    ModelFacingSource(owner="catalog", name="price text", collect=lambda: PRICE_TEXT_TEXTS),
    ModelFacingSource(
        owner="catalog",
        name="price schemas",
        collect=lambda: [mapping_schema(), extraction_schema()],
    ),
    ModelFacingSource(owner="decisions", name="Jev questions", collect=lambda: [policy_wording()]),
    ModelFacingSource(owner="decisions", name="dataset tools", collect=generation_texts),
    ModelFacingSource(owner="inventory", name="taxonomy refusals", collect=lambda: TAXONOMY_TEXTS),
    ModelFacingSource(
        owner="inventory", name="supply category prompts", collect=lambda: CATEGORY_TEXTS
    ),
    ModelFacingSource(
        owner="inventory",
        name="supply category schema",
        collect=lambda: [placement_schema()],
    ),
    ModelFacingSource(owner="memory", name="extraction prompts", collect=lambda: EXTRACTION_TEXTS),
    ModelFacingSource(owner="memory", name="embedding prefixes", collect=lambda: EMBEDDING_TEXTS),
    ModelFacingSource(
        owner="memory", name="summary and box prompts", collect=lambda: SUMMARY_TEXTS
    ),
    ModelFacingSource(
        owner="studio", name="the platform layer's frame", collect=lambda: PLATFORM_TEXTS
    ),
    *slice_tool_sources(),
)
