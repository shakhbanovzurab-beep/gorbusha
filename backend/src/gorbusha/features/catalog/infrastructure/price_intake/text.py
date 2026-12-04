"""LLM extraction of free-text offers, batched and cached, with a code fallback."""

import structlog

from gorbusha.features.catalog.application.price_intake.contracts import (
    SupplierContext,
    TextExtractor,
    TextOutcome,
)
from gorbusha.features.catalog.domain.price_intake.enums import (
    Availability,
    PriceType,
)
from gorbusha.features.catalog.domain.price_intake.fingerprint import text_fingerprint
from gorbusha.features.catalog.domain.price_intake.inline import (
    TextContext,
    parse_text_sheet,
)
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
)
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, text_of
from gorbusha.features.catalog.infrastructure.price_intake.cache import JsonFileCache
from gorbusha.features.catalog.infrastructure.price_intake.llm import (
    StructuredLlmClient,
    StructuredLlmError,
)
from gorbusha.features.catalog.infrastructure.price_intake.settings import (
    PriceParserSettings,
)
from gorbusha.features.catalog.infrastructure.price_intake.text_prompt import (
    PROMPT_VERSION,
    SYSTEM,
    prompt,
)
from gorbusha.features.catalog.infrastructure.price_intake.text_rows import (
    items_of,
    row_of,
)
from gorbusha.features.catalog.infrastructure.price_intake.text_schema import ExtractionBatch

log = structlog.stdlib.get_logger(__name__)


class LlmTextExtractor(TextExtractor):
    """Reads free text in batches; the deterministic parser covers failed lines."""

    def __init__(
        self,
        client: StructuredLlmClient,
        cache: JsonFileCache,
        settings: PriceParserSettings,
    ) -> None:
        self._client = client
        self._cache = cache
        self._batch_size = settings.batch_size
        self._max_tokens = settings.max_output_tokens
        self._model = settings.model_list[0] if settings.model_list else "unknown"

    async def aclose(self) -> None:
        """Close the model pool when the runtime stops."""
        await self._client.aclose()

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome:
        """Extract every line, using the model only for batches the cache does not know."""
        parse_context = _context_of(context)
        fallback = parse_text_sheet(sheet, parse_context)
        fallback_rows = _rows_by_number(fallback.rows)
        fallback_rejected = {entry.row: entry for entry in fallback.quarantine}
        lines = _lines_of(sheet)
        rows: list[CanonicalRow] = []
        rejected: list[QuarantineEntry] = []
        used_llm = False
        cache_hit = False
        for start in range(0, len(lines), self._batch_size):
            batch = lines[start : start + self._batch_size]
            cached = self._cached(batch, context)
            if cached is not None:
                rows.extend(cached.rows)
                rejected.extend(cached.quarantine)
                cache_hit = True
                continue
            outcome, called = await self._batch(
                batch, sheet, context, fallback_rows, fallback_rejected
            )
            rows.extend(outcome.rows)
            rejected.extend(outcome.quarantine)
            used_llm = used_llm or called
            if called:
                self._store(batch, context, outcome)
        return TextOutcome(tuple(rows), tuple(rejected), used_llm=used_llm, cache_hit=cache_hit)

    async def _batch(
        self,
        batch: tuple[tuple[int, str], ...],
        sheet: RawSheet,
        context: SupplierContext,
        fallback_rows: dict[int, CanonicalRow],
        fallback_rejected: dict[int, QuarantineEntry],
    ) -> tuple[TextOutcome, bool]:
        try:
            answer = await self._client.complete_json(
                schema_name="price_text_extraction",
                schema=ExtractionBatch.model_json_schema(),
                system=SYSTEM,
                user=prompt(batch, sheet, context),
                max_tokens=self._max_tokens,
            )
        except StructuredLlmError as error:
            log.warning(
                "Извлечение текста прайса не удалось",
                filename=context.filename,
                sheet=sheet.name,
                code=error.code,
                status=error.status,
            )
            return _fallback(batch, fallback_rows, fallback_rejected), False
        items = items_of(answer)
        rows: list[CanonicalRow] = []
        rejected: list[QuarantineEntry] = []
        for line_row, line in batch:
            item = items.get(line_row)
            built = None if item is None else row_of(item, line, sheet, context)
            if built is not None:
                rows.append(built)
            elif line_row in fallback_rows:
                rows.append(fallback_rows[line_row])
            elif line_row in fallback_rejected:
                rejected.append(fallback_rejected[line_row])
            else:
                rejected.append(_quarantine(sheet.name, line_row, "llm_line_missing", line))
        return TextOutcome(tuple(rows), tuple(rejected), used_llm=True), True

    def _cached(
        self, batch: tuple[tuple[int, str], ...], context: SupplierContext
    ) -> TextOutcome | None:
        key = _cache_key(batch, context, self._model)
        payload = self._cache.read("text", key)
        if payload is None:
            return None
        try:
            rows = tuple(CanonicalRow.model_validate(item) for item in payload.get("rows", []))
            rejected = tuple(
                QuarantineEntry.model_validate(item) for item in payload.get("quarantine", [])
            )
        except ValueError:
            return None
        return TextOutcome(rows, rejected, used_llm=False, cache_hit=True)

    def _store(
        self,
        batch: tuple[tuple[int, str], ...],
        context: SupplierContext,
        outcome: TextOutcome,
    ) -> None:
        key = _cache_key(batch, context, self._model)
        self._cache.write(
            "text",
            key,
            {
                "rows": [row.model_dump(mode="json") for row in outcome.rows],
                "quarantine": [entry.model_dump(mode="json") for entry in outcome.quarantine],
            },
        )


def _fallback(
    batch: tuple[tuple[int, str], ...],
    rows: dict[int, CanonicalRow],
    rejected: dict[int, QuarantineEntry],
) -> TextOutcome:
    accepted = tuple(rows[row] for row, _ in batch if row in rows)
    refused = tuple(rejected[row] for row, _ in batch if row in rejected)
    return TextOutcome(accepted, refused)


def _lines_of(sheet: RawSheet) -> tuple[tuple[int, str], ...]:
    lines: list[tuple[int, str]] = []
    for number, cells in sheet.filled_rows():
        text = " ".join(text_of(cell) for cell in cells if text_of(cell))
        if text:
            lines.append((number, text))
    return tuple(lines)


def _rows_by_number(rows: tuple[CanonicalRow, ...]) -> dict[int, CanonicalRow]:
    mapping: dict[int, CanonicalRow] = {}
    for row in rows:
        number = row.raw_payload.get("source_row")
        if isinstance(number, int):
            mapping.setdefault(number, row)
    return mapping


def _context_of(context: SupplierContext) -> TextContext:
    lowered = context.filename.casefold()
    if "предзаказ" in lowered or "preorder" in lowered:
        return TextContext(
            default_year=context.default_year,
            price_type=PriceType.PREORDER,
            availability=Availability.PREORDER,
        )
    return TextContext(default_year=context.default_year)


def _cache_key(batch: tuple[tuple[int, str], ...], context: SupplierContext, model: str) -> str:
    return text_fingerprint(batch, f"{PROMPT_VERSION}|{model}|{context.supplier}")


def _quarantine(sheet: str, row: int, code: str, line: str) -> QuarantineEntry:
    return QuarantineEntry(sheet=sheet, row=row, code=code, raw_payload={"line": line[:1000]})
