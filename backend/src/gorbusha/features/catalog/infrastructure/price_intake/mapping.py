"""Column mapping by the model, cached per sheet structure, checked against the data.

The deterministic header reading is fast but cannot know what a bare price column means or
which of two code columns is the article. The model sees the sheet's first rows once per
structure and answers a column plan; the plan that reads more of the sheet's rows wins, and
on a tie the model's, whose price meanings are kept where the header said nothing.
"""

import hashlib
from typing import Any, Final

import structlog

from gorbusha.features.catalog.application.price_intake.contracts import (
    MappingOutcome,
    SheetMapper,
    SupplierContext,
)
from gorbusha.features.catalog.domain.price_intake.amounts import currency_in
from gorbusha.features.catalog.domain.price_intake.columns import parse_table
from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.fingerprint import structure_fingerprint
from gorbusha.features.catalog.domain.price_intake.headers import (
    KNOWN_FIELDS,
    ColumnPlan,
    PriceColumn,
)
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet
from gorbusha.features.catalog.infrastructure.price_intake.cache import IntakeCache
from gorbusha.features.catalog.infrastructure.price_intake.llm import (
    StructuredLlmClient,
    StructuredLlmError,
)
from gorbusha.features.catalog.infrastructure.price_intake.mapping_prompt import (
    PROMPT_VERSION,
    SYSTEM,
    mapping_prompt,
    mapping_schema,
)

log = structlog.stdlib.get_logger(__name__)
SCORED_ROWS: Final = 300
MAX_TOKENS: Final = 2048


class LlmSheetMapper(SheetMapper):
    """Maps a table sheet once per structure; later uploads of the same shape hit the cache."""

    def __init__(self, client: StructuredLlmClient, cache: IntakeCache) -> None:
        self._client = client
        self._cache = cache

    async def plan_for(
        self, sheet: RawSheet, heuristic: ColumnPlan | None, context: SupplierContext
    ) -> MappingOutcome:
        """The better of the cached or fresh model plan and the deterministic one."""
        key = _cache_key(sheet)
        cached = await self._cache.read("mappings", key)
        if cached is not None:
            plan = _plan_of(cached.get("plan"), sheet)
            if plan is not None:
                return MappingOutcome(_better(sheet, heuristic, plan, context), "cache")
        try:
            answer = await self._client.complete_json(
                schema_name="price_column_mapping",
                schema=mapping_schema(),
                system=SYSTEM,
                user=mapping_prompt(sheet, context.filename),
                max_tokens=MAX_TOKENS,
            )
        except StructuredLlmError as error:
            log.warning("Модель не разметила колонки прайса", sheet=sheet.name, code=error.code)
            return MappingOutcome(heuristic, "heuristic")
        plan = _plan_of(_payload(answer), sheet)
        if plan is None:
            return MappingOutcome(heuristic, "heuristic")
        await self._cache.write("mappings", key, {"plan": plan.model_dump(mode="json")})
        return MappingOutcome(_better(sheet, heuristic, plan, context), "llm")


def _cache_key(sheet: RawSheet) -> str:
    material = f"{PROMPT_VERSION}|{sheet.name}|{structure_fingerprint(sheet)}"
    return hashlib.sha256(material.encode()).hexdigest()


def _payload(answer: dict[str, Any]) -> dict[str, Any]:
    raw_columns = answer.get("columns")
    columns = (
        {
            field: value
            for field, value in raw_columns.items()
            if field in KNOWN_FIELDS and isinstance(value, int) and value >= 0
        }
        if isinstance(raw_columns, dict)
        else {}
    )
    prices = [
        {
            "column": item.get("column"),
            "price_type": item.get("price_type"),
            "currency": _currency(item.get("currency")),
        }
        for item in answer.get("price_columns") or []
        if isinstance(item, dict)
    ]
    return {
        "header_row": answer.get("header_row"),
        "columns": columns,
        "price_columns": prices,
        "sheet_brand": _short(answer.get("sheet_brand")),
        "sheet_category": _short(answer.get("sheet_category")),
        "default_currency": _currency(answer.get("default_currency")) or "RUB",
    }


def _currency(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    code = value.strip().upper()
    return code if len(code) == 3 and code.isascii() and code.isalpha() else currency_in(value)


def _short(value: object) -> str | None:
    return value.strip()[:120] or None if isinstance(value, str) else None


def _plan_of(payload: object, sheet: RawSheet) -> ColumnPlan | None:
    if not isinstance(payload, dict):
        return None
    try:
        plan = ColumnPlan.model_validate(payload)
    except ValueError:
        return None
    if plan.name_column is None or not plan.is_valid_for(sheet.width):
        return None
    if plan.header_row >= len(sheet.rows):
        return None
    return plan


def _better(
    sheet: RawSheet, heuristic: ColumnPlan | None, model: ColumnPlan, context: SupplierContext
) -> ColumnPlan:
    if heuristic is None:
        return model
    sample = RawSheet(
        sheet.name, sheet.rows[: max(model.header_row, heuristic.header_row) + SCORED_ROWS]
    )
    model_score = _score(sample, model, context.default_year)
    heuristic_score = _score(sample, heuristic, context.default_year)
    if heuristic_score > model_score:
        return heuristic
    return _with_header_meanings(model, heuristic)


def _score(sheet: RawSheet, plan: ColumnPlan, year: int) -> int:
    outcome = parse_table(sheet, plan, year)
    return len({row.raw_payload.get("source_row") for row in outcome.rows})


def _with_header_meanings(model: ColumnPlan, heuristic: ColumnPlan) -> ColumnPlan:
    """The model's plan, with the price meaning a header spelled out where the model guessed."""
    stated = {
        column.column: column
        for column in heuristic.price_columns
        if column.price_type is not PriceType.BASE
    }
    prices = tuple(_stated(column, stated.get(column.column)) for column in model.price_columns)
    return model.model_copy(update={"price_columns": prices})


def _stated(column: PriceColumn, header: PriceColumn | None) -> PriceColumn:
    if header is None:
        return column
    return column.model_copy(
        update={"price_type": header.price_type, "currency": column.currency or header.currency}
    )
