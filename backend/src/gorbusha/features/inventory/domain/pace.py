"""How fast the store's goods sell: what runs out soon and what does not sell.

Counted from the paid sales the stock itself is counted from. The pace is the last 30 business
days, today included; a good that sold out within them has no days left, a good without a sale
in them has no pace at all.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Final

from gorbusha.features.inventory.domain.products import AssortmentItem, normalize_sku, own_units

PACE_DAYS: Final = 30


@dataclass(frozen=True, slots=True)
class Selling:
    """The paid sales of one SKU: units within the pace window and the last day it sold."""

    recent: int
    last_sold: date


@dataclass(frozen=True, slots=True)
class PacedItem:
    """A good with its pace; `days_left` is whole days of stock, none without recent sales."""

    item: AssortmentItem
    recent: int
    last_sold: date | None
    days_left: int | None


def paced(items: Iterable[AssortmentItem], selling: Mapping[str, Selling]) -> tuple[PacedItem, ...]:
    """Every good with how it sells."""
    return tuple(_paced(item, _selling(item, selling)) for item in items)


def _selling(item: AssortmentItem, selling: Mapping[str, Selling]) -> Selling | None:
    """The sales of every SKU the good stands under."""
    skus = (item.sku,) if item.supply is None else item.supply.skus
    found = [sold for sku in skus if (sold := selling.get(normalize_sku(sku))) is not None]
    if not found:
        return None
    return Selling(sum(sold.recent for sold in found), max(sold.last_sold for sold in found))


def _paced(item: AssortmentItem, selling: Selling | None) -> PacedItem:
    if selling is None:
        return PacedItem(item, recent=0, last_sold=None, days_left=None)
    left = item.stock * PACE_DAYS // selling.recent if selling.recent > 0 else None
    return PacedItem(item, selling.recent, selling.last_sold, left)


def running_out(goods: Iterable[PacedItem], within_days: int) -> tuple[PacedItem, ...]:
    """The goods whose stock lasts no longer than that, the soonest to run out first."""
    lasting = [(good.days_left, good) for good in goods if good.days_left is not None]
    found = [(left, good) for left, good in lasting if left <= within_days]
    # При равном запасе важнее товар, который продаётся быстрее.
    found.sort(key=lambda pair: (pair[0], -pair[1].recent, *_named(pair[1])))
    return tuple(good for _, good in found)


def unsold(goods: Iterable[PacedItem], since: date) -> tuple[PacedItem, ...]:
    """The goods on hand without a paid sale since that day, the longest unsold first."""
    found = [
        good
        for good in goods
        if own_units(good.item) > 0 and (good.last_sold is None or good.last_sold < since)
    ]
    return tuple(sorted(found, key=lambda good: (good.last_sold or date.min, *_named(good))))


def _named(good: PacedItem) -> tuple[str, str]:
    return good.item.name.casefold(), good.item.sku.casefold()
