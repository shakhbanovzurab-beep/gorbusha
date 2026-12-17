"""Resolving parsed rows to one catalogue product (G1.2).

Exact key, a known alias, a vendor SKU, then a guarded fuzzy comparison of the names. The
matcher reads the account's products and aliases once per import and keeps newly made
products in the same pool, so two rows of one file can join each other. A produced alias is
stored for the next import; an uncertain pair stays a new product instead of being merged.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.domain.categories import category_of
from gorbusha.features.catalog.domain.imports import ParsedRow
from gorbusha.features.catalog.domain.matching import (
    CONFIDENCE,
    MARGIN,
    Identity,
    compare,
    identity,
    normalize,
)
from gorbusha.features.catalog.domain.products import product_key
from gorbusha.features.catalog.infrastructure.records import (
    CatalogAlias,
    CatalogProduct,
    ProductOffer,
)


@dataclass(frozen=True, slots=True)
class ResolvedRow:
    """One parsed row and the product it belongs to."""

    row: ParsedRow
    product_id: UUID
    method: str
    confidence: Decimal
    new_product: dict[str, object] | None
    alias: str


@dataclass(frozen=True, slots=True)
class _ProductSeed:
    """The fields of an existing product the matcher needs."""

    id: UUID
    key: str
    name: str
    brand: str | None


@dataclass(frozen=True, slots=True)
class _MatchInput:
    """Everything the pure matching step needs, loaded once in the transaction."""

    org_id: UUID
    rows: tuple[ParsedRow, ...]
    products: Sequence[_ProductSeed]
    aliases: dict[str, UUID]
    skus: dict[str, UUID]
    create: bool


@dataclass(slots=True)
class _CatalogIndex:
    """The account's products, aliases and SKUs, read once for the file."""

    by_key: dict[str, UUID]
    aliases: dict[str, UUID]
    by_sku: dict[str, UUID]
    known: set[UUID]
    pool: list[tuple[UUID, str, str | None]]
    cache: dict[UUID, Identity]


def _new_product(row: ParsedRow, org_id: UUID) -> tuple[UUID, dict[str, object]]:
    facts = identity(row.name, row.brand)
    product_id = new_id()
    return product_id, {
        "id": product_id,
        "org_id": org_id,
        "key": product_key(row.brand, row.name),
        "name": row.name,
        "brand": row.brand,
        "storage": row.storage,
        "color": row.color or next(iter(facts.colors), None),
        "category": category_of(row.name, row.brand).value,
    }


def _best(
    wanted: Identity,
    pool: list[tuple[UUID, str, str | None]],
    cache: dict[UUID, Identity],
    brand: str,
) -> tuple[UUID, float] | None:
    """The closest product in the pool, with the second-best score for the margin."""
    best_score, best_id, second = 0.0, None, 0.0
    for product_id, name, product_brand in pool:
        if brand and product_brand and brand.casefold() != product_brand.casefold():
            continue
        facts = cache.get(product_id) or identity(name, product_brand)
        cache[product_id] = facts
        match = compare(wanted, facts)
        if match is None:
            continue
        if match.score > best_score:
            second, best_score, best_id = best_score, match.score, product_id
        elif match.score > second:
            second = match.score
    if best_id is None or best_score < float(CONFIDENCE) or best_score - second < MARGIN:
        return None
    return best_id, best_score


async def _load_products(session: AsyncSession, org_id: UUID) -> tuple[_ProductSeed, ...]:
    """The account's products, read once for every row of the file."""
    rows = await session.execute(
        select(
            CatalogProduct.id, CatalogProduct.key, CatalogProduct.name, CatalogProduct.brand
        ).where(CatalogProduct.org_id == org_id)
    )
    return tuple(_ProductSeed(pid, key, name, brand) for pid, key, name, brand in rows)


async def _load_aliases(session: AsyncSession, org_id: UUID) -> dict[str, UUID]:
    """The known names and the product each one already points to."""
    return {
        item.normalized: item.product_id
        for item in await session.scalars(select(CatalogAlias).where(CatalogAlias.org_id == org_id))
    }


async def _load_skus(session: AsyncSession, org_id: UUID, skus: set[str]) -> dict[str, UUID]:
    """The offers' SKUs of this account, when the file has any."""
    if not skus:
        return {}
    offers = (
        await session.execute(
            select(ProductOffer.sku, ProductOffer.product_id).where(
                ProductOffer.org_id == org_id, ProductOffer.sku.in_(skus)
            )
        )
    ).all()
    return {sku: product_id for sku, product_id in offers if sku is not None}


def _known(
    row: ParsedRow, key: str, alias: str, index: _CatalogIndex
) -> tuple[UUID, str, Decimal] | None:
    """The product a key, alias or SKU names, when the file may still use it."""
    product_id = (
        index.by_key.get(key)
        or index.aliases.get(alias)
        or (index.by_sku.get(row.sku) if row.sku else None)
    )
    if product_id is None or product_id not in index.known:
        return None
    method = "exact" if index.by_key.get(key) else "alias" if index.aliases.get(alias) else "sku"
    return product_id, method, Decimal("1")


def _fuzzy(row: ParsedRow, index: _CatalogIndex) -> tuple[UUID, str, Decimal] | None:
    """The closest product, when the fuzzy match is confident enough."""
    best = _best(identity(row.name, row.brand), index.pool, index.cache, row.brand)
    if best is None:
        return None
    product_id, score = best
    return product_id, "fuzzy", Decimal(str(round(score, 4)))


def _create(
    row: ParsedRow,
    org_id: UUID,
    key: str,
    index: _CatalogIndex,
    fresh: dict[UUID, dict[str, object]],
) -> tuple[UUID, str, Decimal]:
    """A new product, kept in the pool so a later row of the same file can join it."""
    product_id, created = _new_product(row, org_id)
    fresh[product_id] = created
    index.known.add(product_id)
    index.by_key[key] = product_id
    index.pool.append((product_id, row.name, row.brand))
    return product_id, "new", Decimal("1")


def _resolve_sync(data: _MatchInput) -> list[ResolvedRow]:
    """The CPU part of matching, off the event loop over the loaded index."""
    index = _CatalogIndex(
        by_key={item.key: item.id for item in data.products},
        aliases=data.aliases,
        by_sku=data.skus,
        known={item.id for item in data.products},
        pool=[(item.id, item.name, item.brand) for item in data.products],
        cache={item.id: identity(item.name, item.brand) for item in data.products},
    )
    resolved: list[ResolvedRow] = []
    fresh: dict[UUID, dict[str, object]] = {}
    emitted: set[UUID] = set()
    for row in data.rows:
        key = product_key(row.brand, row.name)
        alias = normalize(row.name)
        found = _known(row, key, alias, index)
        if found is None:
            found = _fuzzy(row, index)
        if found is None and data.create:
            found = _create(row, data.org_id, key, index, fresh)
        if found is None:
            continue
        product_id, method, confidence = found
        new_product = None
        if method == "new" and product_id not in emitted:
            emitted.add(product_id)
            new_product = fresh.get(product_id)
        resolved.append(ResolvedRow(row, product_id, method, confidence, new_product, alias))
    return resolved


async def resolve_rows(
    session: AsyncSession, org_id: UUID, rows: tuple[ParsedRow, ...], *, create: bool = True
) -> list[ResolvedRow]:
    """The product of every row, by key, alias, SKU or a guarded fuzzy match."""
    products = await _load_products(session, org_id)
    aliases = await _load_aliases(session, org_id)
    skus = {row.sku for row in rows if row.sku is not None}
    data = _MatchInput(
        org_id=org_id,
        rows=rows,
        products=products,
        aliases=aliases,
        skus=await _load_skus(session, org_id, skus),
        create=create,
    )
    return await asyncio.to_thread(_resolve_sync, data)
