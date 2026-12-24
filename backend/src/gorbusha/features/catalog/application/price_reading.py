"""The catalogue's price-list reader (`PRICE_LIST_READER`): any file in, offers in roubles out.

The intake gives one canonical row per price column; here the rows of one source row become
one offer with every price by its meaning. Dollars and euros become roubles at the central
bank's latest rate the platform keeps; an amount in a currency with no rate is not guessed,
its row is reported as `currency_without_rate`.
"""

import re
from collections.abc import Awaitable, Callable
from decimal import ROUND_HALF_UP, Decimal
from typing import Final, Protocol

import structlog

from gorbusha.core.exchange_rates.rates import CurrencyPair, ExchangeRates
from gorbusha.features.catalog.application.price_intake.pipeline import (
    FileResult,
    PriceIntakePipeline,
)
from gorbusha.features.catalog.contracts.price_lists import ReadOffer, ReadPriceList, ReadProblem
from gorbusha.features.catalog.domain.price_intake.enums import Availability
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.ports import WorkbookReadError
from gorbusha.features.catalog.domain.supplier_groups import (
    MAX_NAME,
    GroupSource,
    SupplierGroup,
    group_of_column,
)

log = structlog.stdlib.get_logger(__name__)
KOPECK: Final = Decimal("0.01")
MAX_PROBLEMS: Final = 200
type RateOf = Callable[[str], Awaitable[Decimal | None]]


async def rouble_rate(rates: ExchangeRates, currency: str) -> Decimal | None:
    """Roubles for one unit of the currency at the latest rate; None without a rate."""
    pair = {"USD": CurrencyPair.USD_RUB, "EUR": CurrencyPair.EUR_RUB}.get(currency)
    if pair is None:
        return None
    rate = await rates.latest(pair)
    return None if rate is None else rate.value


class IntakeFactory(Protocol):
    """Gives a pipeline for one file."""

    def pipeline(self) -> PriceIntakePipeline: ...


class PriceListReading:
    """Reads a price list with the intake and gathers its offers."""

    def __init__(self, intake: IntakeFactory, rate_of: RateOf) -> None:
        self._intake = intake
        self._rate_of = rate_of

    async def read(self, filename: str, data: bytes) -> ReadPriceList:
        """The file's offers in roubles; an unreadable file is `fatal`, never raised."""
        try:
            result = await self._intake.pipeline().parse_bytes(filename, data)
        except WorkbookReadError as error:
            return ReadPriceList((), fatal=error.code)
        return await self._gathered(result)

    async def _gathered(self, result: FileResult) -> ReadPriceList:
        groups: dict[tuple[str, int, str], list[CanonicalRow]] = {}
        for row in result.rows:
            groups.setdefault(_key(row), []).append(row)
        rates = {code: await self._rate(code) for code in {row.currency for row in result.rows}}
        offers: list[ReadOffer] = []
        problems = [ReadProblem(entry.sheet, entry.row, entry.code) for entry in result.quarantine]
        for (sheet, number, _), rows in groups.items():
            offer = _offer(sheet, number, rows, rates)
            if offer is None:
                problems.append(ReadProblem(sheet, number, "currency_without_rate"))
            else:
                offers.append(offer)
        return ReadPriceList(
            offers=tuple(offers),
            problems=tuple(problems[:MAX_PROBLEMS]),
            skipped=len(problems),
            fatal=result.fatal if not offers else None,
            used_model=any(sheet.used_llm for sheet in result.sheets),
            counters={"rows": len(result.rows), "offers": len(offers), "problems": len(problems)},
        )

    async def _rate(self, currency: str) -> Decimal | None:
        if currency == "RUB":
            return Decimal(1)
        rate = await self._rate_of(currency)
        if rate is None:
            log.warning("Нет курса валюты прайса", currency=currency)
        return rate


def _key(row: CanonicalRow) -> tuple[str, int, str]:
    payload = row.raw_payload
    number = payload.get("source_row")
    sheet = payload.get("source_sheet")
    return (
        sheet if isinstance(sheet, str) else "",
        number if isinstance(number, int) else 0,
        row.raw_name.casefold(),
    )


def _offer(
    sheet: str, number: int, rows: list[CanonicalRow], rates: dict[str, Decimal | None]
) -> ReadOffer | None:
    first = rows[0]
    prices: dict[str, Decimal] = {}
    for row in rows:
        if row.price is None:
            continue
        rate = rates.get(row.currency)
        if rate is None:
            return None
        prices.setdefault(row.price_type.value, (row.price * rate).quantize(KOPECK, ROUND_HALF_UP))
    stocks = [row.stock_qty for row in rows if row.stock_qty is not None]
    return ReadOffer(
        sheet=sheet,
        row=max(number, 1),
        name=display_name(first)[:300],
        brand=first.brand,
        sku=first.sku,
        category=first.category,
        supplier=first.supplier,
        prices=prices,
        stock=max(stocks) if stocks else None,
        preorder=any(row.availability is Availability.PREORDER for row in rows),
        storage_gb=first.storage_gb,
        ram_gb=first.ram_gb,
        color=first.color,
        region=first.region,
        emoji=_emoji(rows),
        source_currency=first.currency,
        group=_group(first),
    )


def _group(row: CanonicalRow) -> SupplierGroup | None:
    """The supplier's group of the row: by its id in 1C, else by the name in the file."""
    external_id, path = row.raw_payload.get("group_id"), row.raw_payload.get("group_path")
    if isinstance(external_id, str) and external_id and isinstance(path, list):
        names = tuple(str(name)[:MAX_NAME] for name in path)
        return SupplierGroup(GroupSource.ONE_C, external_id[:MAX_NAME], names)
    return group_of_column(row.category)


def _emoji(rows: list[CanonicalRow]) -> str | None:
    marker = next((row.raw_payload.get("category_emoji") for row in rows), None)
    return marker if isinstance(marker, str) and marker else None


def display_name(row: CanonicalRow) -> str:
    """The product's name with its brand; a line the code read is rebuilt from its parts."""
    payload = row.raw_payload
    if "line" not in payload or payload.get("extraction") == "llm":
        base = row.raw_name
    else:
        parts: list[str] = []
        if row.brand and not row.model.casefold().startswith(row.brand.casefold()):
            parts.append(row.brand)
        parts.append(row.model)
        if row.storage_gb:
            size = row.storage_gb
            parts.append(f"{size // 1024}TB" if size >= 1024 and size % 1024 == 0 else f"{size}GB")
        if row.color:
            parts.append(row.color)
        base = " ".join(parts)
    return _with_brand(base, row.brand)


def _with_brand(name: str, brand: str | None) -> str:
    """Prefix the known brand when the product name does not already mention it."""
    text = name.strip()
    clean_brand = (brand or "").strip()
    if not clean_brand:
        return text
    token = re.escape(clean_brand.casefold())
    if re.search(rf"(?<!\w){token}(?!\w)", text.casefold()) is not None:
        return text
    return f"{clean_brand} {text}".strip()
