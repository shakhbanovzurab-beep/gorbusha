"""From the reader's offers to the catalogue importer's parsed rows.

The supplier's catalogue keeps the price the supplier pays: the purchase price, else the bare
price column, else the wholesale one, else the retail one; a pre-order list prefers its
pre-order price. A bare price comes before a wholesale column because suppliers print their
cashless price above it (the owner's 1C export). The importer's write side, matching and
quarantine do not change.
"""

from typing import Final

from gorbusha.features.catalog.contracts.price_lists import (
    BASE,
    PREORDER,
    PURCHASE,
    RETAIL,
    WHOLESALE,
    PriceListReader,
    ReadOffer,
    ReadPriceList,
)
from gorbusha.features.catalog.domain.imports import (
    MAX_ERRORS,
    ParsedRow,
    ParseResult,
    PriceListKind,
    RowError,
)
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceCategory, PlaceKind
from gorbusha.features.catalog.domain.products import storage_of

PREFERRED_PRICES: Final = {
    PriceListKind.PRICE: (PURCHASE, BASE, WHOLESALE, RETAIL, PREORDER),
    PriceListKind.PREORDER: (PREORDER, PURCHASE, BASE, WHOLESALE, RETAIL),
    PriceListKind.STOCK: (PURCHASE, BASE, WHOLESALE, RETAIL, PREORDER),
}
CATEGORY_BY_EMOJI: Final = {
    "🎧": PlaceCategory.AUDIO,
    "👓": PlaceCategory.GLASSES,
    "⌚": PlaceCategory.WATCH,
    "🖱": PlaceCategory.MOUSE,
    "🖊": PlaceCategory.PEN,
}


async def parse_price_list_intake(
    reader: PriceListReader, filename: str, data: bytes, kind: PriceListKind
) -> ParseResult:
    """Read an uploaded price list and keep the price the supplier pays for each offer."""
    return parse_result(await reader.read(filename, data), kind)


def parse_result(read: ReadPriceList, kind: PriceListKind) -> ParseResult:
    """The importer's parse result of a read file."""
    rows: list[ParsedRow] = []
    errors = [RowError(row=problem.row, code=problem.code) for problem in read.problems]
    skipped = read.skipped
    for offer in read.offers:
        row = parsed_row(offer, kind)
        if row is None:
            skipped += 1
            errors.append(RowError(row=offer.row, code="price_missing", field="price"))
        else:
            rows.append(row)
    return ParseResult(
        rows=tuple(rows), errors=tuple(errors[:MAX_ERRORS]), fatal=read.fatal, skipped=skipped
    )


def parsed_row(offer: ReadOffer, kind: PriceListKind) -> ParsedRow | None:
    """The offer with the price the supplier pays; a price list's row needs one."""
    price = next(
        (offer.prices[meaning] for meaning in PREFERRED_PRICES[kind] if meaning in offer.prices),
        None,
    )
    if price is None and kind is not PriceListKind.STOCK:
        return None
    return ParsedRow(
        row=offer.row,
        name=offer.name,
        brand=offer.brand or "Без бренда",
        sku=offer.sku,
        price=price,
        stock=_stock(offer, kind),
        currency="RUB",
        storage=storage_of(offer.name) or _storage(offer.storage_gb),
        place=_place(offer),
        color=offer.color,
        group=offer.group,
    )


def _storage(gigabytes: int | None) -> str | None:
    """A memory column's size as the catalogue writes it: `256 GB`, `1 TB`."""
    if gigabytes is None:
        return None
    if gigabytes >= 1024 and gigabytes % 1024 == 0:
        return f"{gigabytes // 1024} TB"
    return f"{gigabytes} GB"


def _stock(offer: ReadOffer, kind: PriceListKind) -> int | None:
    if kind is PriceListKind.PREORDER or offer.preorder:
        return 0
    if kind is PriceListKind.STOCK:
        return offer.stock if offer.stock is not None else 1
    return offer.stock


def _place(offer: ReadOffer) -> OfferPlace | None:
    if offer.emoji:
        return OfferPlace(
            PlaceKind.CATEGORY,
            category=CATEGORY_BY_EMOJI.get(offer.emoji, PlaceCategory.OTHER),
            emoji=offer.emoji,
        )
    if offer.region:
        return OfferPlace(PlaceKind.COUNTRY, code=offer.region)
    return None


__all__ = ["parse_price_list_intake", "parse_result", "parsed_row"]
