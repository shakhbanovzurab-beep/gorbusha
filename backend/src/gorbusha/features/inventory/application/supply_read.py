"""Reading what the positions of an on-demand showcase are made of (ADR 0125)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.supply import MARKET_SUPPLY, SupplyGoods
from gorbusha.features.inventory.application.supply_filing import read_filing
from gorbusha.features.inventory.domain.markup import MarkupKind, StoreMarkup
from gorbusha.features.inventory.domain.positions import SupplyView
from gorbusha.features.inventory.domain.products import AssortmentItem, normalize_sku
from gorbusha.features.inventory.domain.supply import Decision, SupplyScope, SupplySettings
from gorbusha.features.inventory.infrastructure.supply_records import (
    StoreSupplyGood,
    StoreSupplyLink,
    StoreSupplySettings,
)
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES, OpenPurchase
from gorbusha.features.sales.contracts.inventory import SoldLine


@dataclass(frozen=True, slots=True)
class SupplyRead:
    """The view the positions are built from, with the market and the purchases behind it."""

    view: SupplyView
    market: SupplyGoods
    links: Mapping[UUID, str]
    purchases: tuple[OpenPurchase, ...]

    def key_of(self, product_id: UUID) -> str | None:
        """Which good a supplier's product is: what it was when ordered, else what it is now."""
        return product_key(product_id, self.links, self.market)


async def read_supply_settings(session: AsyncSession, org_id: UUID) -> SupplySettings:
    """The store's broadcast; a store that never switched it on has it off."""
    row = await session.get(StoreSupplySettings, org_id)
    if row is None:
        return SupplySettings()
    return SupplySettings(
        enabled=row.enabled,
        scope=SupplyScope(row.scope),
        suppliers_off=frozenset(UUID(item) for item in row.suppliers_off),
    )


async def read_supply(
    session: AsyncSession,
    ports: PortDirectory,
    org_id: UUID,
    own: Sequence[AssortmentItem],
    trade: tuple[Iterable[SoldLine], StoreMarkup | None],
) -> SupplyRead | None:
    """What the store's goods are merged with, or None while the broadcast is off."""
    settings = await read_supply_settings(session, org_id)
    if not settings.enabled:
        return None
    return await supply_of(session, ports, org_id, own, (settings, *trade))


async def supply_of(
    session: AsyncSession,
    ports: PortDirectory,
    org_id: UUID,
    own: Sequence[AssortmentItem],
    trade: tuple[SupplySettings, Iterable[SoldLine], StoreMarkup | None],
) -> SupplyRead:
    """The same under the given settings, for the moment the switch itself moves."""
    settings, sold, markup = trade
    market = await ports.get(MARKET_SUPPLY).goods(session)
    decisions = await _decisions(session, org_id)
    links = await read_links(session, org_id)
    known = market.by_key.keys() | decisions.keys() | set(links.values())
    keys, similar = _identify(ports, own, (market, links, known))
    purchases = await ports.get(STORE_PURCHASES).open_purchases(session, org_id)
    incoming: dict[str, int] = {}
    for line in purchases:
        key = product_key(line.product_id, links, market)
        if key is not None and line.incoming:
            incoming[key] = incoming.get(key, 0) + line.incoming
    view = SupplyView(
        settings=settings,
        decisions=decisions,
        listings=market.by_key,
        keys=keys,
        similar=similar,
        incoming=incoming,
        sold={normalize_sku(line.sku): line.quantity for line in sold},
        markup=markup,
        filing=await read_filing(session, org_id, market),
    )
    return SupplyRead(view, market, links, purchases)


async def read_links(session: AsyncSession, org_id: UUID) -> dict[UUID, str]:
    """The good every product the store ordered was."""
    rows = await session.execute(
        select(StoreSupplyLink.product_id, StoreSupplyLink.sku).where(
            StoreSupplyLink.org_id == org_id
        )
    )
    return {product_id: sku for product_id, sku in rows}


def product_key(product_id: UUID, links: Mapping[UUID, str], market: SupplyGoods) -> str | None:
    """The key of a supplier's product: the recorded one first, the market's one else."""
    linked = links.get(product_id)
    if linked is not None:
        return linked
    listing = market.by_product.get(product_id)
    return None if listing is None else listing.identity.key


def decision_of(row: StoreSupplyGood) -> Decision:
    """The domain view of a decision row."""
    markup = None
    if row.markup_kind is not None and row.markup_value is not None:
        markup = StoreMarkup(MarkupKind(row.markup_kind), row.markup_value)
    return Decision(
        included=row.included,
        supplier_id=row.supplier_id,
        markup=markup,
        retail_price=row.retail_price,
        category=row.category,
        settled=row.settled,
    )


async def _decisions(session: AsyncSession, org_id: UUID) -> dict[str, Decision]:
    rows = await session.scalars(select(StoreSupplyGood).where(StoreSupplyGood.org_id == org_id))
    return {row.sku: decision_of(row) for row in rows}


def _identify(
    ports: PortDirectory,
    own: Sequence[AssortmentItem],
    facts: tuple[SupplyGoods, Mapping[UUID, str], set[str]],
) -> tuple[dict[UUID, str], dict[UUID, tuple[str, ...]]]:
    """The key of every own good the platform knows, and the countries of the near misses.

    A good nobody ever offered keeps to itself: two of the store's own cards are joined only
    when they are a product the market has a key for.
    """
    market, links, known = facts
    supply = ports.get(MARKET_SUPPLY)
    keys: dict[UUID, str] = {}
    similar: dict[UUID, tuple[str, ...]] = {}
    for item in own:
        ref = item.id or item.product_id
        if ref is None:
            continue
        if item.product_id is not None:
            key = product_key(item.product_id, links, market)
            if key is not None:
                keys[ref] = key
                continue
        found = supply.identify(
            item.name, memory=item.memory, color=item.color, country=item.country
        )
        if found is None:
            continue
        if found.key in known:
            keys[ref] = found.key
        elif not found.country and found.model in market.countries:
            similar[ref] = market.countries[found.model]
    return keys, similar
