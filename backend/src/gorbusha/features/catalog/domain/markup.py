"""Markup rules and the sale price (G1).

The most specific rule wins: a product override, then a product rule, a category rule, a
vendor rule and finally the all-products rule; within one scope the highest priority wins.
A percent adds that share of the purchase price and rounds the sale price up to the nearest
50 roubles (a price ending in 00 or 50); a fixed rule adds rubles and rounds half up to a
whole rouble. The sale price is never negative.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from enum import StrEnum
from uuid import UUID

WHOLE = Decimal("1")
PRICE_STEP = Decimal("50")
ZERO = Decimal("0")


class MarkupScope(StrEnum):
    """Where a rule applies; the narrower scope beats the wider one."""

    ALL = "all"
    CATEGORY = "category"
    VENDOR = "vendor"
    PRODUCT = "product"


class MarkupKind(StrEnum):
    """A share of the purchase price or a fixed sum in roubles."""

    PERCENT = "percent"
    FIXED = "fixed"


@dataclass(frozen=True, slots=True)
class MarkupRule:
    """One active or disabled rule of an account."""

    id: UUID
    scope: MarkupScope
    target: str
    kind: MarkupKind
    value: Decimal
    active: bool
    priority: int = 0


@dataclass(frozen=True, slots=True)
class MarkupOverride:
    """A per-product markup that beats every rule."""

    kind: MarkupKind
    value: Decimal


@dataclass(frozen=True, slots=True)
class Markup:
    """The markup chosen for a product, and the scope it came from."""

    kind: MarkupKind
    value: Decimal
    source: MarkupScope | None = None


NO_MARKUP = Markup(MarkupKind.PERCENT, ZERO)


def resolve_markup(
    product: str,
    category: str,
    vendor_id: UUID | None,
    rules: tuple[MarkupRule, ...],
    override: MarkupOverride | None = None,
) -> Markup:
    """The override, else the narrowest rule, else no markup."""
    if override is not None:
        return Markup(override.kind, override.value, MarkupScope.PRODUCT)

    targets = {
        MarkupScope.PRODUCT: product,
        MarkupScope.CATEGORY: category,
        MarkupScope.VENDOR: "" if vendor_id is None else str(vendor_id),
        MarkupScope.ALL: "all",
    }
    for scope in (
        MarkupScope.PRODUCT,
        MarkupScope.CATEGORY,
        MarkupScope.VENDOR,
        MarkupScope.ALL,
    ):
        best = _best_rule(rules, scope, targets[scope])
        if best is not None:
            return Markup(best.kind, best.value, scope)
    return NO_MARKUP


def _best_rule(rules: tuple[MarkupRule, ...], scope: MarkupScope, target: str) -> MarkupRule | None:
    matching = [
        rule for rule in rules if rule.active and rule.scope is scope and rule.target == target
    ]
    if not matching:
        return None
    return max(matching, key=lambda rule: rule.priority)


def price_with_markup(purchase: Decimal, markup: Markup) -> Decimal:
    """The sale price: percent rounds up to 50 roubles, fixed is a whole non-negative rouble."""
    if markup.kind is MarkupKind.PERCENT:
        raw = purchase * (Decimal("1") + markup.value / Decimal("100"))
        if markup.value > ZERO:
            rounded = (raw / PRICE_STEP).to_integral_value(rounding=ROUND_CEILING) * PRICE_STEP
        else:
            rounded = raw.quantize(WHOLE, rounding=ROUND_HALF_UP)
    else:
        rounded = (purchase + markup.value).quantize(WHOLE, rounding=ROUND_HALF_UP)
    return max(ZERO, rounded)


def markup_percent(purchase: Decimal, markup: Markup) -> Decimal:
    """The markup as a share of the purchase price, for averages and the fixed-sum rules."""
    if purchase <= ZERO:
        return ZERO
    if markup.kind is MarkupKind.PERCENT:
        return markup.value
    return (markup.value / purchase) * Decimal("100")
