"""Value objects of a store's editable draft (G2.2)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DraftItemFacts:
    """One line of a draft, with the supplier name the store can read without RLS."""

    id: UUID
    supplier_id: UUID
    supplier_name: str
    product_id: UUID
    name: str
    sku: str | None
    quantity: int
    price: Decimal
    currency: str
    # Страна, из которой заказан товар; None — не названа, берётся цена карточки.
    country: str | None = None


@dataclass(frozen=True, slots=True)
class DraftFacts:
    """A draft and its lines."""

    id: UUID
    status: str
    delivery: str
    payment: str
    comment: str
    items: tuple[DraftItemFacts, ...]
    created_at: datetime
    updated_at: datetime

    @property
    def total(self) -> Decimal:
        return sum((item.price * item.quantity for item in self.items), Decimal("0"))

    @property
    def units(self) -> int:
        return sum(item.quantity for item in self.items)

    @property
    def supplier_count(self) -> int:
        return len({item.supplier_id for item in self.items})


@dataclass(frozen=True, slots=True)
class DraftPatch:
    """The fields of a draft the store may change."""

    delivery: str | None = None
    payment: str | None = None
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class AddLine:
    """What the store sends when adding a market product to its draft."""

    supplier_id: UUID
    product_id: UUID
    quantity: int
    # Код ISO; пустая строка — предложения, у которых поставщик не назвал страну.
    country: str | None = None
