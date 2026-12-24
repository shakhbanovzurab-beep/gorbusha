"""Resolving parsed rows to one catalogue product (G1.2).

Exact key, a known alias, the vendor's SKU, then the same characteristics written
differently (`domain.matching.same_product`). The matcher reads the account's products and
aliases once per import. A produced alias is stored for the next import; an uncertain pair
stays a new product instead of being merged.

A supplier lists each product once, so two rows of one file with different names are two
products unless their characteristics are equal to the last word. Rows are therefore resolved
in three passes over the file — keys, then aliases and SKUs, then spellings — and a product
one row has taken is given to another only under that condition. Otherwise the second row
would vanish from the catalogue and its price with it.

One name with two SKUs in one country is two articles with two prices, not one product: the
second becomes a product of its own, and later files find it by its SKU before anything else.
"""

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Text, any_, literal, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.application.catalog_index import (
    CatalogIndex,
    KnownCatalogue,
    NamedRow,
    ProductSeed,
)
from gorbusha.features.catalog.domain.categories import category_of
from gorbusha.features.catalog.domain.imports import ParsedRow
from gorbusha.features.catalog.domain.matching import identity
from gorbusha.features.catalog.infrastructure.records import (
    CatalogAlias,
    CatalogProduct,
    ProductOffer,
)


class Purpose(StrEnum):
    """What the resolved rows are for: new offers, new quantities, or quantities alone."""

    REPLACE = "replace"
    RESTOCK = "restock"
    # Строка остатков без цены не создаёт товар: у него не было бы цены.
    RESTOCK_KNOWN = "restock_known"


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
class _MatchInput:
    """Everything the pure matching step needs, loaded once in the transaction."""

    org_id: UUID
    rows: tuple[ParsedRow, ...]
    known: KnownCatalogue
    purpose: Purpose


def _new_product(row: ParsedRow, org_id: UUID, key: str) -> tuple[UUID, dict[str, object]]:
    facts = identity(row.name, row.brand)
    product_id = new_id()
    return product_id, {
        "id": product_id,
        "org_id": org_id,
        "key": key,
        "name": row.name,
        "brand": row.brand,
        "storage": row.storage,
        "color": row.color or next(iter(facts.colors), None),
        "category": category_of(row.name, row.brand).value,
    }


async def _load_products(session: AsyncSession, org_id: UUID) -> tuple[ProductSeed, ...]:
    """The account's products, read once for every row of the file."""
    rows = await session.execute(
        select(
            CatalogProduct.id, CatalogProduct.key, CatalogProduct.name, CatalogProduct.brand
        ).where(CatalogProduct.org_id == org_id)
    )
    return tuple(ProductSeed(pid, key, name, brand) for pid, key, name, brand in rows)


async def _load_aliases(session: AsyncSession, org_id: UUID) -> dict[str, UUID]:
    """The known names and the product each one already points to."""
    return {
        item.normalized: item.product_id
        for item in await session.scalars(select(CatalogAlias).where(CatalogAlias.org_id == org_id))
    }


async def _load_skus(
    session: AsyncSession, org_id: UUID, vendor_id: UUID, skus: set[str]
) -> dict[str, UUID]:
    """The SKUs of this vendor's offers, when the file has any; each vendor numbers its own."""
    if not skus:
        return {}
    offers = (
        await session.execute(
            select(ProductOffer.sku, ProductOffer.product_id).where(
                ProductOffer.org_id == org_id,
                ProductOffer.vendor_id == vendor_id,
                ProductOffer.sku == any_(literal(sorted(skus), ARRAY(Text))),
            )
        )
    ).all()
    return {sku: product_id for sku, product_id in offers if sku is not None}


def _resolve_sync(data: _MatchInput) -> list[ResolvedRow]:
    """The CPU part of matching, off the event loop over the loaded index."""
    index = CatalogIndex(data.known, restock=data.purpose is not Purpose.REPLACE)
    lines = [NamedRow.of(row) for row in data.rows]
    found = [index.by_article(line) for line in lines]
    found = [known or index.by_key(line) for line, known in zip(lines, found, strict=True)]
    found = [known or index.by_alias_or_sku(line) for line, known in zip(lines, found, strict=True)]
    resolved: list[ResolvedRow] = []
    for line, known in zip(lines, found, strict=True):
        # Артикул и ключ проверяются ещё раз: такой товар могла создать предыдущая строка файла.
        given = known or index.by_article(line) or index.by_key(line) or index.by_spelling(line)
        created: dict[str, object] | None = None
        if given is None:
            if data.purpose is Purpose.RESTOCK_KNOWN:
                continue
            product_id, created = _new_product(line.row, data.org_id, index.new_key(line))
            given = index.add(line, product_id)
        resolved.append(
            ResolvedRow(
                line.row, given.product_id, given.method, given.confidence, created, line.alias
            )
        )
    return resolved


async def resolve_rows(
    session: AsyncSession,
    org_id: UUID,
    vendor_id: UUID,
    rows: tuple[ParsedRow, ...],
    purpose: Purpose = Purpose.REPLACE,
) -> list[ResolvedRow]:
    """The product of every row, by SKU and key, alias, the vendor's SKU or another spelling."""
    products = await _load_products(session, org_id)
    aliases = await _load_aliases(session, org_id)
    skus = {row.sku for row in rows if row.sku is not None}
    data = _MatchInput(
        org_id=org_id,
        rows=rows,
        known=KnownCatalogue(products, aliases, await _load_skus(session, org_id, vendor_id, skus)),
        purpose=purpose,
    )
    return await asyncio.to_thread(_resolve_sync, data)
