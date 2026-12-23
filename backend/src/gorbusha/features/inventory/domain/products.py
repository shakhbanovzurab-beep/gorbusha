"""The store's assortment: bought goods, manual items, stock and retail prices (G11.1).

The assortment is a read model over three sources: the store's delivered order lines,
its paid consumer sales and the store's own settings. A bought product keeps the latest
purchase price and supplier, its delivered quantity and the paid quantity of its SKU; the
store's settings add a retail price and a stock correction. A manual item has no purchase
and starts from its own stock. Nothing here touches a framework or a driver.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from enum import StrEnum
from uuid import UUID

PURCHASE = "purchase"
MANUAL = "manual"
ZERO = Decimal("0")
WHOLE = Decimal("1")
PRICE_STEP = Decimal("50")


class MarkupKind(StrEnum):
    """How the store marks a purchase up: a share or a fixed sum."""

    PERCENT = "percent"
    FIXED = "fixed"


@dataclass(frozen=True, slots=True)
class StoreMarkup:
    """The store's own markup over the purchase price, before the retail price."""

    kind: MarkupKind
    value: Decimal


def price_with_markup(purchase: Decimal, markup: StoreMarkup) -> Decimal:
    """The retail price: percent rounds up to 50 roubles, fixed is a whole non-negative rouble."""
    if markup.kind is MarkupKind.PERCENT:
        raw = purchase * (Decimal("1") + markup.value / Decimal("100"))
        if markup.value > ZERO:
            rounded = (raw / PRICE_STEP).to_integral_value(rounding=ROUND_CEILING) * PRICE_STEP
        else:
            rounded = raw.quantize(WHOLE, rounding=ROUND_HALF_UP)
    else:
        rounded = (purchase + markup.value).quantize(WHOLE, rounding=ROUND_HALF_UP)
    return max(ZERO, rounded)


@dataclass(frozen=True, slots=True)
class Purchase:
    """One delivered order line."""

    product_id: UUID
    sku: str | None
    name: str
    supplier_name: str
    quantity: int
    price: Decimal
    delivered_at: datetime


@dataclass(frozen=True, slots=True)
class Sold:
    """The paid quantity of one SKU."""

    sku: str
    quantity: int


@dataclass(frozen=True, slots=True)
class ManualDraft:
    """A new off-platform item the store adds by hand."""

    sku: str
    name: str
    supplier_name: str = ""
    category: str = ""
    memory: str = ""
    color: str = ""
    country: str = ""
    purchase_price: Decimal | None = None
    retail_price: Decimal | None = None
    stock: int = 0


@dataclass(frozen=True, slots=True)
class ProductPatch:
    """The fields a manual item or a bought product's settings may change."""

    provided: frozenset[str]
    name: str | None = None
    sku: str | None = None
    supplier_name: str | None = None
    category: str | None = None
    memory: str | None = None
    color: str | None = None
    country: str | None = None
    purchase_price: Decimal | None = None
    retail_price: Decimal | None = None
    stock_adjustment: int | None = None


@dataclass(frozen=True, slots=True)
class Setting:
    """A store product row: a manual item or the store's settings for a bought product."""

    id: UUID
    product_id: UUID | None
    sku: str | None
    name: str | None
    supplier_name: str | None
    purchase_price: Decimal | None
    retail_price: Decimal | None
    stock_adjustment: int
    manual: bool
    updated_at: datetime
    category: str = ""
    memory: str = ""
    color: str = ""
    country: str = ""
    hidden_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class AssortmentItem:
    """One row of the store's assortment as the store sees it."""

    id: UUID | None
    product_id: UUID | None
    sku: str
    name: str
    supplier_name: str
    purchase_price: Decimal | None
    retail_price: Decimal | None
    purchased: int
    sold: int
    stock_adjustment: int
    stock: int
    source: str
    updated_at: datetime | None
    category: str = ""
    memory: str = ""
    color: str = ""
    country: str = ""
    delivered_at: datetime | None = None


def normalize_sku(sku: str | None) -> str:
    """The SKU key sales are matched by: trimmed and case-folded."""
    return (sku or "").strip().casefold()


def build_assortment(
    purchases: tuple[Purchase, ...],
    sold: tuple[Sold, ...],
    settings: tuple[Setting, ...],
    markup: StoreMarkup | None = None,
) -> tuple[AssortmentItem, ...]:
    """Merge the purchases, sales, settings and markup into the assortment."""
    sold_by_sku = {normalize_sku(line.sku): line.quantity for line in sold}
    settings_by_product = {
        setting.product_id: setting
        for setting in settings
        if not setting.manual and setting.product_id is not None
    }
    by_product: dict[UUID, list[Purchase]] = {}
    for line in purchases:
        by_product.setdefault(line.product_id, []).append(line)
    items = [
        _bought(product_id, lines, sold_by_sku, setting, markup)
        for product_id, lines in by_product.items()
        for setting in (settings_by_product.get(product_id),)
        if not _hidden_purchase(setting, lines)
    ]
    items.extend(
        _manual(setting, sold_by_sku, markup)
        for setting in settings
        if setting.manual and setting.hidden_at is None
    )
    return tuple(
        sorted(
            items,
            key=lambda item: (
                item.name.casefold(),
                item.sku.casefold(),
                str(item.product_id or item.id or ""),
            ),
        )
    )


def visible_in_assortment(
    *, manual: bool, hidden_at: datetime | None, delivered_at: datetime | None
) -> bool:
    """Whether a product row shows in the store's assortment."""
    if manual:
        return hidden_at is None
    return delivered_at is not None and (hidden_at is None or hidden_at < delivered_at)


def _hidden_purchase(setting: Setting | None, lines: list[Purchase]) -> bool:
    return not visible_in_assortment(
        manual=False,
        hidden_at=None if setting is None else setting.hidden_at,
        delivered_at=lines[-1].delivered_at,
    )


def _bought(
    product_id: UUID,
    lines: list[Purchase],
    sold_by_sku: dict[str, int],
    setting: Setting | None,
    markup: StoreMarkup | None,
) -> AssortmentItem:
    latest = lines[-1]
    purchased = sum(line.quantity for line in lines)
    sku = latest.sku or ""
    sold = sold_by_sku.get(normalize_sku(sku), 0)
    adjustment = 0 if setting is None else setting.stock_adjustment
    explicit = None if setting is None else setting.retail_price
    retail = (
        explicit
        if explicit is not None
        else (None if markup is None else price_with_markup(latest.price, markup))
    )
    return AssortmentItem(
        id=None if setting is None else setting.id,
        product_id=product_id,
        sku=sku,
        name=latest.name,
        supplier_name=latest.supplier_name,
        category="" if setting is None else setting.category,
        memory="" if setting is None else setting.memory,
        color="" if setting is None else setting.color,
        country="" if setting is None else setting.country,
        purchase_price=latest.price,
        retail_price=retail,
        purchased=purchased,
        sold=sold,
        stock_adjustment=adjustment,
        stock=max(0, purchased - sold + adjustment),
        source=PURCHASE,
        delivered_at=latest.delivered_at,
        updated_at=latest.delivered_at if setting is None else setting.updated_at,
    )


def _manual(
    setting: Setting, sold_by_sku: dict[str, int], markup: StoreMarkup | None
) -> AssortmentItem:
    sku = setting.sku or ""
    sold = sold_by_sku.get(normalize_sku(sku), 0)
    retail = setting.retail_price
    if retail is None and setting.purchase_price is not None and markup is not None:
        retail = price_with_markup(setting.purchase_price, markup)
    return AssortmentItem(
        id=setting.id,
        product_id=None,
        sku=sku,
        name=setting.name or "",
        supplier_name=setting.supplier_name or "",
        category=setting.category,
        memory=setting.memory,
        color=setting.color,
        country=setting.country,
        purchase_price=setting.purchase_price,
        retail_price=retail,
        purchased=0,
        sold=sold,
        stock_adjustment=setting.stock_adjustment,
        stock=max(0, setting.stock_adjustment - sold),
        source=MANUAL,
        updated_at=setting.updated_at,
    )


def check_manual_sku(
    sku: str,
    settings: tuple[Setting, ...],
    purchase_skus: set[str],
    *,
    exclude_id: UUID | None = None,
) -> None:
    """A manual SKU may not collide with a store setting or with a bought product."""
    key = normalize_sku(sku)
    if key in purchase_skus or any(
        normalize_sku(item.sku) == key for item in settings if item.id != exclude_id
    ):
        raise SkuTakenError


class SkuTakenError(ValueError):
    """The store already has a product with this SKU."""
