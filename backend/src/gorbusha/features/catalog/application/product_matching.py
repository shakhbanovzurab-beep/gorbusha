"""Resolving parsed rows to one catalogue product (G1.2).

Exact key, a known alias, a vendor SKU, then a guarded fuzzy comparison of the names. The
matcher reads the account's products and aliases once per import and keeps newly made
products in the same pool, so two rows of one file can join each other. A produced alias is
stored for the next import; an uncertain pair stays a new product instead of being merged.
"""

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
        "color": next(iter(facts.colors), None),
        "category": category_of(row.name, row.brand).value,
    }


def _best(
    wanted: Identity,
    pool: list[tuple[UUID, str, str | None]],
    cache: dict[UUID, Identity],
    brand: str,
) -> tuple[UUID, float] | None:
    """The closest product in the pool, with the second-best score for the margin."""
    found: list[tuple[float, UUID]] = []
    for product_id, name, product_brand in pool:
        if brand and product_brand and brand.casefold() != product_brand.casefold():
            continue
        facts = cache.get(product_id) or identity(name, product_brand)
        cache[product_id] = facts
        match = compare(wanted, facts)
        if match is not None:
            found.append((match.score, product_id))
    found.sort(reverse=True)
    if not found:
        return None
    best = found[0]
    second = found[1][0] if len(found) > 1 else 0.0
    if best[0] < float(CONFIDENCE) or best[0] - second < MARGIN:
        return None
    return best[1], best[0]


async def resolve_rows(
    session: AsyncSession, org_id: UUID, rows: tuple[ParsedRow, ...], *, create: bool = True
) -> list[ResolvedRow]:
    """The product of every row, by key, alias, SKU or a guarded fuzzy match."""
    products = list(
        await session.scalars(select(CatalogProduct).where(CatalogProduct.org_id == org_id))
    )
    aliases = {
        item.normalized: item.product_id
        for item in await session.scalars(select(CatalogAlias).where(CatalogAlias.org_id == org_id))
    }
    by_key = {item.key: item.id for item in products}
    known = {item.id for item in products}
    pool: list[tuple[UUID, str, str | None]] = [
        (item.id, item.name, item.brand) for item in products
    ]
    cache: dict[UUID, Identity] = {item.id: identity(item.name, item.brand) for item in products}
    skus = {row.sku for row in rows if row.sku is not None}
    offers = (
        (
            await session.execute(
                select(ProductOffer.sku, ProductOffer.product_id).where(
                    ProductOffer.org_id == org_id, ProductOffer.sku.in_(skus)
                )
            )
        ).all()
        if skus
        else []
    )
    by_sku = {sku: product_id for sku, product_id in offers if sku is not None}

    resolved: list[ResolvedRow] = []
    fresh: dict[UUID, dict[str, object]] = {}
    emitted: set[UUID] = set()
    for row in rows:
        key = product_key(row.brand, row.name)
        alias = normalize(row.name)
        product_id = (
            by_key.get(key) or aliases.get(alias) or (by_sku.get(row.sku) if row.sku else None)
        )
        method = "exact" if by_key.get(key) else "alias" if aliases.get(alias) else "sku"
        confidence = Decimal("1")
        if product_id is not None and product_id not in known:
            product_id = None
        if product_id is None:
            best = _best(identity(row.name, row.brand), pool, cache, row.brand)
            if best is not None:
                product_id, score = best
                method, confidence = "fuzzy", Decimal(str(round(score, 4)))
            elif create:
                product_id, created = _new_product(row, org_id)
                fresh[product_id] = created
                known.add(product_id)
                by_key[key] = product_id
                pool.append((product_id, row.name, row.brand))
                method, confidence = "new", Decimal("1")
            else:
                continue
        new_product = None
        if method == "new" and product_id not in emitted:
            emitted.add(product_id)
            new_product = fresh.get(product_id)
        resolved.append(ResolvedRow(row, product_id, method, confidence, new_product, alias))
    return resolved
