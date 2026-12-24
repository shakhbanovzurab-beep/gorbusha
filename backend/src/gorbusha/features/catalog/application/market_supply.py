"""The suppliers' goods for a store's on-demand showcase (`MARKET_SUPPLY`, ADR 0125)."""

import asyncio
import hashlib
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.contracts.supply import (
    GoodIdentity,
    SupplyGoods,
    SupplyListing,
    good_id,
)
from gorbusha.features.catalog.domain.sameness import color_of
from gorbusha.features.catalog.domain.supply import good_keys
from gorbusha.features.catalog.domain.traits import GoodTraits, product_traits

SUPPLY: Final = sa.table(
    "market_supply",
    sa.column("listing_id"),
    sa.column("supplier_id"),
    sa.column("supplier_name"),
    sa.column("product_id"),
    sa.column("sku"),
    sa.column("name"),
    sa.column("brand"),
    sa.column("category"),
    sa.column("storage"),
    sa.column("color"),
    sa.column("country"),
    sa.column("price"),
    sa.column("available"),
    sa.column("best"),
    sa.column("supplier_group"),
)
# Отпечаток рынка: любое изменение цены, остатка, резерва или поставщика меняет его.
FINGERPRINT: Final = sa.text(
    "SELECT count(*), COALESCE(sum(hashtextextended(s::text, 0)), 0) FROM public.market_supply s"
)


@dataclass(frozen=True, slots=True)
class _Snapshot:
    """The listings read at one state of the market."""

    fingerprint: tuple[int, Decimal]
    goods: SupplyGoods


class MarketSupplyReader:
    """Reads the market once per change of it, however many showcases ask.

    Every store reads the same listings, and turning rows into listings costs the event loop
    more than the query. The fingerprint is computed by PostgreSQL in the caller's
    transaction, so a cached answer is never older than the market the caller sees.

    Callers that meet a changed market read it one after another: each reading holds every
    listing in memory, and several at once exceeded the memory of a queue worker.
    """

    def __init__(self) -> None:
        self._snapshot: _Snapshot | None = None
        self._reading = asyncio.Lock()

    async def goods(self, session: AsyncSession) -> SupplyGoods:
        """Every active supplier's listing in roubles, cheapest first within a product."""
        count, total = (await session.execute(FINGERPRINT)).one()
        fingerprint = (int(count), Decimal(total))
        async with self._reading:
            known = self._snapshot
            if known is not None and known.fingerprint == fingerprint:
                return known.goods
            rows = (await session.execute(_listings())).mappings().all()
            # Разбор тысяч названий — секунды процессора: цикл событий его не ждёт.
            goods = await asyncio.to_thread(_described, rows)
            self._snapshot = _Snapshot(fingerprint, goods)
            return goods

    async def listings_of(
        self, session: AsyncSession, products: Collection[UUID]
    ) -> Mapping[UUID, SupplyListing]:
        """The listings of these products alone: one order must not cost the whole market."""
        rows = await session.execute(_listings().where(SUPPLY.c.product_id.in_(products)))
        return _indexed(_parsed(rows.mappings())).by_product

    def identify(
        self, name: str, *, memory: str = "", color: str = "", country: str = ""
    ) -> GoodIdentity | None:
        """The product a store's own good is, by its name and characteristics."""
        keys = good_keys("", name, memory, color, country)
        return None if keys is None else GoodIdentity(*keys)


def _listings() -> sa.Select[Any]:
    return sa.select(SUPPLY).order_by(SUPPLY.c.price, SUPPLY.c.listing_id, SUPPLY.c.country)


def _parsed(rows: Iterable[sa.RowMapping]) -> list[SupplyListing]:
    return [item for row in rows if (item := _listing(row)) is not None]


def _described(rows: Sequence[sa.RowMapping]) -> SupplyGoods:
    """The market with what every good's name says, for the stores' own category trees."""
    listings = _parsed(rows)
    brands = {row["product_id"]: row["brand"] or "" for row in rows}
    goods = _indexed(listings)
    traits = {key: _traits(items, brands) for key, items in goods.by_key.items()}
    models = "\n".join(sorted({item.model for item in traits.values()}))
    return replace(
        goods,
        traits=traits,
        vocabulary=frozenset(word for item in traits.values() for word in item.words),
        models=hashlib.sha256(models.encode()).hexdigest()[:32],
    )


def _traits(listings: Sequence[SupplyListing], brands: Mapping[UUID, str]) -> GoodTraits:
    """The reading of one good: the same whichever supplier is the cheapest today."""
    readings = [
        product_traits(item.name, brands[item.product_id], item.identity.country, item.groups)
        for item in sorted(listings, key=lambda item: str(item.product_id))
    ]
    return next((item for item in readings if item.types), readings[0])


def _listing(row: sa.RowMapping) -> SupplyListing | None:
    keys = good_keys(
        row["brand"], row["name"], row["storage"] or "", row["color"] or "", row["country"] or ""
    )
    if keys is None:
        return None
    return SupplyListing(
        identity=GoodIdentity(*keys),
        supplier_id=row["supplier_id"],
        supplier_name=row["supplier_name"],
        product_id=row["product_id"],
        place=row["country"] or "",
        sku=row["sku"] or "",
        name=row["name"],
        category=row["category"],
        memory=row["storage"] or "",
        color=color_of(row["name"], row["color"]),
        price=Decimal(row["price"]),
        available=int(row["available"]),
        best=row["best"],
        groups=tuple(row["supplier_group"] or ()),
    )


def _indexed(listings: Sequence[SupplyListing]) -> SupplyGoods:
    by_key: dict[str, list[SupplyListing]] = {}
    countries: dict[str, set[str]] = {}
    for item in listings:
        by_key.setdefault(item.identity.key, []).append(item)
        if item.identity.country:
            countries.setdefault(item.identity.model, set()).add(item.identity.country)
    return SupplyGoods(
        by_key={key: tuple(items) for key, items in by_key.items()},
        by_product={item.product_id: item for item in listings if item.best}
        | {good_id(item.product_id, item.place): item for item in listings},
        countries={model: tuple(sorted(codes)) for model, codes in countries.items()},
    )
