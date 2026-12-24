"""The products a price list's rows may join, and the ones its rows have already taken.

Products are taken by the row's country and SKU: a second SKU of the same name in the same
country is another article, so it never joins the product of the first.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Self
from uuid import UUID

from gorbusha.features.catalog.domain.imports import ParsedRow
from gorbusha.features.catalog.domain.known_products import KnownProducts
from gorbusha.features.catalog.domain.matching import (
    Identity,
    disagrees,
    identity,
    normalize,
    same_product,
)
from gorbusha.features.catalog.domain.places import place_key
from gorbusha.features.catalog.domain.products import normalized_name, product_key, variant_key


@dataclass(frozen=True, slots=True)
class ProductSeed:
    """The fields of an existing product the matcher needs."""

    id: UUID
    key: str
    name: str
    brand: str | None


@dataclass(frozen=True, slots=True)
class KnownCatalogue:
    """What the account has before the file: its products, aliases and the vendor's SKUs."""

    products: Sequence[ProductSeed]
    aliases: dict[str, UUID]
    skus: dict[str, UUID]


@dataclass(frozen=True, slots=True)
class FoundProduct:
    """The product a row was given and how it was recognised."""

    product_id: UUID
    method: str
    confidence: Decimal = Decimal(1)


@dataclass(frozen=True, slots=True)
class NamedRow:
    """A row with what the matcher reads off its name."""

    row: ParsedRow
    key: str
    alias: str
    facts: Identity
    place: str
    article: str

    @classmethod
    def of(cls, row: ParsedRow) -> Self:
        """What the matcher compares: the key, the alias, the words, the country, the SKU."""
        return cls(
            row,
            product_key(row.brand, row.name),
            normalize(row.name),
            identity(row.name, row.brand),
            place_key(row.place),
            normalized_name(row.sku or ""),
        )

    @property
    def own_key(self) -> str:
        """The key this row's product has when another article took the plain one."""
        return variant_key(self.key, self.article)


class CatalogIndex:
    """The account's products, aliases and SKUs, with the products this file has taken."""

    def __init__(self, known: KnownCatalogue, *, restock: bool) -> None:
        self._by_key = {item.key: item.id for item in known.products}
        self._keys = {item.id: item.key for item in known.products}
        self._restock = restock
        self._aliases = known.aliases
        self._by_sku = known.skus
        self._facts = {item.id: identity(item.name, item.brand) for item in known.products}
        self._known = KnownProducts()
        for product_id, facts in self._facts.items():
            self._known.add(product_id, facts)
        # Чей артикул назвал товар в каждой стране: второй артикул туда же — другой товар.
        self._taken: dict[UUID, dict[str, str]] = {}

    def by_article(self, line: NamedRow) -> FoundProduct | None:
        """The product of this name that already has this very SKU.

        A stock list often leaves the country out, so its rows meet in one place: there the
        stored SKU is enough.
        """
        if not line.article:
            return None
        stored = self._by_sku.get(line.row.sku or "")
        if (
            stored is not None
            and self._keys.get(stored) in {line.key, line.own_key}
            and (self._restock or self._open(stored, line))
        ):
            return self._take(FoundProduct(stored, "exact"), line)
        own = self._by_key.get(line.own_key)
        return None if own is None else self._take(FoundProduct(own, "exact"), line)

    def by_key(self, line: NamedRow) -> FoundProduct | None:
        """The product with this brand and name, unless another article has its place."""
        product_id = self._by_key.get(line.key)
        if product_id is None or not self._open(product_id, line):
            return None
        return self._take(FoundProduct(product_id, "exact"), line)

    def by_alias_or_sku(self, line: NamedRow) -> FoundProduct | None:
        """The product an earlier import joined this name to, or the vendor's SKU names."""
        product_id = self._aliases.get(line.alias)
        if product_id in self._facts and self._free(product_id, line):
            return self._take(FoundProduct(product_id, "alias"), line)
        product_id = self._by_sku.get(line.row.sku) if line.row.sku else None
        if (
            product_id in self._facts
            and self._free(product_id, line)
            and not disagrees(line.facts, self._facts[product_id])
        ):
            return self._take(FoundProduct(product_id, "sku"), line)
        return None

    def by_spelling(self, line: NamedRow) -> FoundProduct | None:
        """The product with the same characteristics under another spelling."""
        found = self._known.find(line.facts)
        if found is None or not self._free(found[0], line):
            return None
        return self._take(FoundProduct(found[0], "fuzzy", found[1].confidence), line)

    def add(self, line: NamedRow, product_id: UUID) -> FoundProduct:
        """A new product; a later row of the same file may join it."""
        self._by_key[self.new_key(line)] = product_id
        self._facts[product_id] = line.facts
        self._known.add(product_id, line.facts)
        return self._take(FoundProduct(product_id, "new"), line)

    def new_key(self, line: NamedRow) -> str:
        """The key a new product gets: the plain one, or the article's when that is taken."""
        return line.own_key if line.key in self._by_key else line.key

    def _take(self, found: FoundProduct, line: NamedRow) -> FoundProduct:
        self._taken.setdefault(found.product_id, {}).setdefault(line.place, line.article)
        return found

    def _open(self, product_id: UUID, line: NamedRow) -> bool:
        """Whether no other article of this file has the product in the row's country."""
        article = self._taken.get(product_id, {}).get(line.place, "")
        return not article or not line.article or article == line.article

    def _free(self, product_id: UUID, line: NamedRow) -> bool:
        """Whether a row may have this product: untaken, or the row is the same to a word."""
        if product_id not in self._taken:
            return True
        match = same_product(line.facts, self._facts[product_id])
        return match is not None and match.score == 1.0 and self._open(product_id, line)
