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
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Text, any_, literal, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.domain.categories import category_of
from gorbusha.features.catalog.domain.imports import ParsedRow
from gorbusha.features.catalog.domain.known_products import KnownProducts
from gorbusha.features.catalog.domain.matching import (
    Identity,
    disagrees,
    identity,
    normalize,
    same_product,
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


@dataclass(frozen=True, slots=True)
class _Found:
    """The product a row was given and how it was recognised."""

    product_id: UUID
    method: str
    confidence: Decimal = Decimal(1)


@dataclass(frozen=True, slots=True)
class _Line:
    """A row with what the matcher reads off its name."""

    row: ParsedRow
    key: str
    alias: str
    facts: Identity


class _CatalogIndex:
    """The account's products, aliases and SKUs, with the products this file has taken."""

    def __init__(self, data: _MatchInput) -> None:
        self._by_key = {item.key: item.id for item in data.products}
        self._aliases = data.aliases
        self._by_sku = data.skus
        self._facts = {item.id: identity(item.name, item.brand) for item in data.products}
        self._known = KnownProducts()
        for product_id, facts in self._facts.items():
            self._known.add(product_id, facts)
        self._taken: set[UUID] = set()

    def by_key(self, line: _Line) -> _Found | None:
        """The product with this brand and name."""
        product_id = self._by_key.get(line.key)
        return None if product_id is None else self._take(_Found(product_id, "exact"))

    def by_alias_or_sku(self, line: _Line) -> _Found | None:
        """The product an earlier import joined this name to, or the vendor's SKU names."""
        product_id = self._aliases.get(line.alias)
        if product_id in self._facts and self._free(product_id, line.facts):
            return self._take(_Found(product_id, "alias"))
        product_id = self._by_sku.get(line.row.sku) if line.row.sku else None
        if (
            product_id in self._facts
            and self._free(product_id, line.facts)
            and not disagrees(line.facts, self._facts[product_id])
        ):
            return self._take(_Found(product_id, "sku"))
        return None

    def by_spelling(self, line: _Line) -> _Found | None:
        """The product with the same characteristics under another spelling."""
        found = self._known.find(line.facts)
        if found is None or not self._free(found[0], line.facts):
            return None
        return self._take(_Found(found[0], "fuzzy", found[1].confidence))

    def add(self, line: _Line, product_id: UUID) -> _Found:
        """A new product; a later row of the same file may join it."""
        self._by_key[line.key] = product_id
        self._facts[product_id] = line.facts
        self._known.add(product_id, line.facts)
        return self._take(_Found(product_id, "new"))

    def _take(self, found: _Found) -> _Found:
        self._taken.add(found.product_id)
        return found

    def _free(self, product_id: UUID, facts: Identity) -> bool:
        """Whether a row may have this product: untaken, or the row is the same to a word."""
        if product_id not in self._taken:
            return True
        match = same_product(facts, self._facts[product_id])
        return match is not None and match.score == 1.0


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
    index = _CatalogIndex(data)
    lines = [
        _Line(
            row,
            product_key(row.brand, row.name),
            normalize(row.name),
            identity(row.name, row.brand),
        )
        for row in data.rows
    ]
    found = [index.by_key(line) for line in lines]
    found = [known or index.by_alias_or_sku(line) for line, known in zip(lines, found, strict=True)]
    resolved: list[ResolvedRow] = []
    for line, known in zip(lines, found, strict=True):
        # Ключ проверяется ещё раз: такой товар могла создать предыдущая строка файла.
        given = known or index.by_key(line) or index.by_spelling(line)
        created: dict[str, object] | None = None
        if given is None:
            if not data.create:
                continue
            product_id, created = _new_product(line.row, data.org_id)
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
    *,
    create: bool = True,
) -> list[ResolvedRow]:
    """The product of every row, by key, alias, the vendor's SKU or another spelling."""
    products = await _load_products(session, org_id)
    aliases = await _load_aliases(session, org_id)
    skus = {row.sku for row in rows if row.sku is not None}
    data = _MatchInput(
        org_id=org_id,
        rows=rows,
        products=products,
        aliases=aliases,
        skus=await _load_skus(session, org_id, vendor_id, skus),
        create=create,
    )
    return await asyncio.to_thread(_resolve_sync, data)
