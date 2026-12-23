"""A product as the showcase shows it: what a buyer may see, whichever side sells it."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class ShopProduct:
    ref: str
    name: str
    sku: str
    brand: str
    category: str
    price: Decimal
    stock: int
    currency: str
    model: str = ""
    storage: str = ""
    color: str = ""
    country: str = ""
    countries: tuple[str, ...] = ()
    cost: Decimal = Decimal("0")
    # Прежние ссылки на ту же позицию: корзина и избранное покупателя переживают объединение.
    aliases: tuple[str, ...] = ()
