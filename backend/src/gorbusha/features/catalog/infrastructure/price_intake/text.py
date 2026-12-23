"""Reading lines with the model: free-text sheets and rows the code could not read.

Lines go to the model in batches, a few at once, each batch cached by its fingerprint. A
file's model work is bounded by a row budget; past it, and when a batch fails, the
deterministic reading of the line stands, or the line stays in quarantine with its reason.
"""

import asyncio
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import structlog

from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType
from gorbusha.features.catalog.domain.price_intake.fingerprint import text_fingerprint
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.ports import (
    SupplierContext,
    TextExtractor,
    TextOutcome,
)
from gorbusha.features.catalog.domain.price_intake.price_meaning import stated_meanings
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, text_of
from gorbusha.features.catalog.infrastructure.price_intake.cache import IntakeCache
from gorbusha.features.catalog.infrastructure.price_intake.llm import (
    StructuredLlmClient,
    StructuredLlmError,
)
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings
from gorbusha.features.catalog.infrastructure.price_intake.text_prompt import (
    PROMPT_VERSION,
    SYSTEM,
    extraction_prompt,
    extraction_schema,
)
from gorbusha.features.catalog.infrastructure.price_intake.text_rows import items_of, rows_of
from gorbusha.features.catalog.infrastructure.price_intake.text_schema import ExtractedOffer

log = structlog.stdlib.get_logger(__name__)
PREORDER_WORDS: Final = ("предзаказ", "preorder", "pre-order")
type Lines = tuple[tuple[int, str], ...]


@dataclass(frozen=True, slots=True)
class _Scope:
    """Which lines to read as offers and what the document says about its prices."""

    own: frozenset[int]
    stated: frozenset[PriceType]
    preorder: bool


class LlmTextExtractor(TextExtractor):
    """Reads lines in cached batches within one file's budget of model rows."""

    def __init__(
        self, client: StructuredLlmClient, cache: IntakeCache, settings: PriceParserSettings
    ) -> None:
        self._client = client
        self._cache = cache
        self._batch = settings.batch_size
        self._tokens = settings.max_output_tokens
        self._gate = asyncio.Semaphore(settings.concurrency)
        self._budget = settings.max_model_rows

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome:
        """A free-text sheet: the model reads its lines, the code covers what it could not.

        A line the model passed over as a heading or a note is not an offer and is not
        reported; a line it never saw keeps the code's reading or its quarantine reason.
        """
        fallback = parse_text_sheet(sheet, _text_context(context))
        read = await self.read_lines(sheet.name, lines_of(sheet), context)
        found = {_row_number(row) for row in read.rows}
        rows = [*read.rows, *(row for row in fallback.rows if _row_number(row) not in found)]
        kept = {_row_number(row) for row in rows}
        rejected = tuple(entry for entry in fallback.quarantine if entry.row not in kept)
        return TextOutcome(tuple(rows), rejected, read.used_llm, read.cache_hit)

    async def read_lines(
        self,
        sheet: str,
        lines: Lines,
        context: SupplierContext,
        own: frozenset[int] | None = None,
    ) -> TextOutcome:
        """The offers of these lines; with `own`, the other lines are context for them.

        Lines past the file's budget are not sent: their rows keep the code's reading.
        """
        wanted = own if own is not None else frozenset(number for number, _ in lines)
        allowed = min(len(wanted), max(self._budget, 0))
        self._budget -= allowed
        kept = frozenset(sorted(wanted)[:allowed])
        batches = _batches(lines, kept, self._batch)
        stated = stated_meanings((context.filename, sheet, *(text for _, text in lines)))
        scope = _Scope(kept, stated, is_preorder_file(context.filename))
        outcomes = await asyncio.gather(
            *(self._read(sheet, batch, context, scope) for batch in batches)
        )
        return TextOutcome(
            tuple(row for outcome in outcomes for row in outcome.rows),
            (),
            used_llm=any(outcome.used_llm for outcome in outcomes),
            cache_hit=any(outcome.cache_hit for outcome in outcomes),
        )

    async def _read(
        self, sheet: str, batch: Lines, context: SupplierContext, scope: _Scope
    ) -> TextOutcome:
        key = _cache_key(batch, sheet)
        cached = await self._cache.read("text", key)
        if cached is not None:
            items = items_of(cached)
            return TextOutcome(_rows(items, batch, sheet, scope), cache_hit=True)
        async with self._gate:
            try:
                answer = await self._client.complete_json(
                    schema_name="price_line_extraction",
                    schema=extraction_schema(),
                    system=SYSTEM,
                    user=extraction_prompt(batch, context.filename, sheet),
                    max_tokens=self._tokens,
                )
            except StructuredLlmError as error:
                log.warning("Модель не прочитала строки прайса", sheet=sheet, code=error.code)
                return TextOutcome()
        items = items_of(answer)
        await self._cache.write(
            "text", key, {"items": [item.model_dump(mode="json") for item in items.values()]}
        )
        return TextOutcome(_rows(items, batch, sheet, scope), used_llm=True)


def lines_of(sheet: RawSheet) -> Lines:
    """Every filled row of a sheet as one line of its non-empty cells."""
    return tuple(
        (number, " ".join(text for cell in cells if (text := text_of(cell))))
        for number, cells in sheet.filled_rows()
    )


def _batches(lines: Lines, own: frozenset[int], size: int) -> list[Lines]:
    """Batches of about `size` lines to read, each with up to three lines before it as context.

    A price line such as `🇮🇳 104500` names no product: the line above it does, so a batch
    never starts without the lines that give its first offer a name.
    """
    batches: list[Lines] = []
    current: list[tuple[int, str]] = []
    counted = 0
    for index, (number, text) in enumerate(lines):
        if number not in own:
            continue
        if not current:
            current = [line for line in lines[max(index - 3, 0) : index] if line[0] not in own]
        current.append((number, text))
        counted += 1
        if counted >= size:
            batches.append(tuple(current))
            current, counted = [], 0
    if current:
        batches.append(tuple(current))
    return batches


def _rows(
    items: dict[int, ExtractedOffer],
    batch: Lines,
    sheet: str,
    scope: _Scope,
) -> tuple[CanonicalRow, ...]:
    texts = dict(batch)
    return tuple(
        row
        for item in items.values()
        if item.row in texts and item.row in scope.own
        for row in rows_of(item, texts[item.row], sheet, scope.stated, preorder=scope.preorder)
    )


def is_preorder_file(filename: str) -> bool:
    """Whether the file is named as a pre-order list."""
    lowered = filename.casefold()
    return any(word in lowered for word in PREORDER_WORDS)


def _text_context(context: SupplierContext) -> TextContext:
    if not is_preorder_file(context.filename):
        return TextContext(default_year=context.default_year)
    return TextContext(
        default_year=context.default_year,
        price_type=PriceType.PREORDER,
        availability=Availability.PREORDER,
    )


def _row_number(row: CanonicalRow) -> int:
    number = row.raw_payload.get("source_row")
    return number if isinstance(number, int) else 0


def _cache_key(batch: Sequence[tuple[int, str]], sheet: str) -> str:
    material = text_fingerprint(tuple(batch), f"{PROMPT_VERSION}|{sheet}")
    return hashlib.sha256(material.encode()).hexdigest()
