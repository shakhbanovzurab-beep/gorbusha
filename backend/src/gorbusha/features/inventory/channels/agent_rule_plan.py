"""One rule over the store's goods, frozen good by good and reported in the server's numbers."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import AssortmentFilters, filter_items
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.frozen_goods import write_frozen_goods
from gorbusha.features.inventory.application.price_changes import announce_prices, cost_basis
from gorbusha.features.inventory.channels.agent_rule_specs import GoodsRule
from gorbusha.features.inventory.channels.agent_specs import Edited, RuleFigures
from gorbusha.features.inventory.domain.markup import MarkupKind, StoreMarkup, price_with_markup
from gorbusha.features.inventory.domain.products import ZERO, AssortmentItem, own_units
from gorbusha.features.inventory.domain.repricing import PriceRule, PriceRuleKind

EXAMPLES = 5
SKIPPED_SHOWN = 20
CARD_LINES = 40
NOTHING_FITS = (
    "no good fits {what}, so nothing was changed; check the names with inventory.categories and "
    "inventory.products"
)
type Scopes = Mapping[str, frozenset[str]]


class NothingFitsError(LookupError):
    """No good of the store fits the rule, or one of the names it gives."""

    def __init__(self, what: str) -> None:
        super().__init__(what)
        self.what = what

    def tool_error(self) -> ToolError:
        """The refusal as the model reads it."""
        problem = NOTHING_FITS.format(what=self.what)
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "rule", "problem": problem})


def fitting(
    goods: tuple[AssortmentItem, ...], rule: GoodsRule, scopes: Scopes
) -> list[AssortmentItem]:
    """The goods every filter of the rule holds for.

    `scopes` gives each named category with everything under it. A category or a supplier that
    no good has is a mistake in the rule: it is refused whole, never applied to the rest.
    """
    unknown = _unknown_names(goods, rule, scopes)
    if unknown:
        raise NothingFitsError(", ".join(unknown))
    categories = frozenset(key for scope in scopes.values() for key in scope)
    suppliers = frozenset(key_of(name) for name in rule.suppliers)
    words = [key_of(word) for word in rule.words if word.strip()]
    spared = {key_of(sku) for sku in rule.except_skus}

    def fits(item: AssortmentItem) -> bool:
        if key_of(item.sku) in spared:
            return False
        if categories and key_of(item.category) not in categories:
            return False
        if suppliers and key_of(item.supplier_name) not in suppliers:
            return False
        named = f"{item.sku} {item.name}".casefold()
        return all(word in named for word in words)

    stocked = filter_items(goods, AssortmentFilters(stock=rule.stock))
    return [item for item in stocked if fits(item)]


def _unknown_names(goods: tuple[AssortmentItem, ...], rule: GoodsRule, scopes: Scopes) -> list[str]:
    """The categories and suppliers of the rule that no good has."""
    filed = {key_of(item.category) for item in goods}
    sellers = {key_of(item.supplier_name) for item in goods}
    return [
        *(f"category '{name}'" for name, scope in scopes.items() if not scope & filed),
        *(f"supplier '{name}'" for name in rule.suppliers if key_of(name) not in sellers),
    ]


def price_rule(rule: GoodsRule) -> PriceRule | None:
    """The rule's price change, when it has one."""
    step = None if rule.round_to is None else Decimal(rule.round_to)
    for kind, value in (
        (PriceRuleKind.PERCENT, rule.price_percent),
        (PriceRuleKind.AMOUNT, rule.price_amount),
        (PriceRuleKind.OVER_COST, rule.over_cost_percent),
    ):
        if value is not None:
            return PriceRule(kind, value, step)
    return None


def rule_plan(
    goods: tuple[AssortmentItem, ...], rule: GoodsRule, scopes: Scopes
) -> dict[str, JsonValue]:
    """Every fitting good's new values, the card's lines and the figures of the answer."""
    found = fitting(goods, rule, scopes)
    if not found:
        raise NothingFitsError("these filters together")
    prices = price_rule(rule)
    category = None if rule.category is None else rule.category.strip()
    entries: list[JsonValue] = []
    lines: list[str] = []
    skipped: list[str] = []
    below_cost, before, after = 0, ZERO, ZERO
    for item in found:
        price = None if prices is None else _new_price(item, rule, prices)
        if prices is not None and price is None:
            skipped.append(item.sku)
            continue
        entry, parts = _values(item, price, category)
        if "retail_price" in entry and _follows_supplier(item):
            entry["markup_percent"] = str(rule.over_cost_percent)
        if not parts:
            continue
        entries.append(entry)
        lines.append(f"{item.sku} {item.name}: {'; '.join(parts)}")
        if price is not None:
            cost = cost_basis(item)
            below_cost += cost is not None and price < cost
            before += own_units(item) * (item.retail_price or ZERO)
            after += own_units(item) * price
    return {
        "action": "edit", "entries": entries, "lines": card_lines(lines),
        "count": len(entries),
        "figures": {
            "matched": len(found), "skipped": len(skipped),
            "skipped_skus": list(skipped[:SKIPPED_SHOWN]), "below_cost": below_cost,
            "retail_value_before": str(before), "retail_value_after": str(after),
            "examples": list(lines[:EXAMPLES]),
        },
    }  # fmt: skip


def _follows_supplier(item: AssortmentItem) -> bool:
    return item.supply is not None and item.supply.broadcast


def _new_price(item: AssortmentItem, rule: GoodsRule, prices: PriceRule) -> Decimal | None:
    """The good's price by the rule.

    The price of a supplier's good follows the supplier, so it takes only a markup over the
    cost: a number counted from today's price would stop it following.
    """
    if not _follows_supplier(item):
        return prices.price_of(item)
    cost = cost_basis(item)
    if rule.over_cost_percent is None or cost is None:
        return None
    return price_with_markup(cost, StoreMarkup(MarkupKind.PERCENT, rule.over_cost_percent))


async def apply_rule(
    session: AsyncSession, ports: PortDirectory, org: UUID, plan: Mapping[str, JsonValue]
) -> Edited:
    """Write the frozen values of every good at once; the figures are the plan's own."""
    await lock_account_trade(session, org)
    raw = plan.get("entries")
    entries = [entry for entry in raw if isinstance(entry, dict)] if isinstance(raw, list) else []
    _found, changed = await write_frozen_goods(session, org, entries, datetime.now(UTC))
    if any("retail_price" in entry for entry in entries):
        await announce_prices(session, ports, org)
    figures = RuleFigures.model_validate(plan["figures"])
    return Edited(done=changed, refused=[], changed=changed > 0, rule=figures)


def rule_targets(plan: Mapping[str, JsonValue]) -> tuple[str, ...]:
    """The goods the rule changes and the category it files them in, as conflict keys."""
    raw = plan.get("entries")
    entries = [entry for entry in raw if isinstance(entry, dict)] if isinstance(raw, list) else []
    keys = [
        f"good:{entry.get('row') or entry.get('product_id') or entry.get('supply')}"
        for entry in entries
    ]
    keys += [f"category:{entry['category']}" for entry in entries if "category" in entry]
    return tuple(dict.fromkeys(keys)) or ("edit",)


def _values(
    item: AssortmentItem, price: Decimal | None, category: str | None
) -> tuple[dict[str, JsonValue], list[str]]:
    entry: dict[str, JsonValue] = {
        "row": None if item.id is None else str(item.id),
        "product_id": None if item.product_id is None else str(item.product_id),
        "supply": None if item.supply is None else item.supply.sku,
    }
    parts: list[str] = []
    if price is not None and price != item.retail_price:
        entry["retail_price"] = str(price)
        parts.append(f"retail {item.retail_price} → {price}")
    if category is not None and category != item.category.strip():
        entry["category"] = category
        parts.append(f"category {item.category or 'none'} → {category or 'none'}")
    return entry, parts


def card_lines(lines: Sequence[str]) -> list[JsonValue]:
    """The first lines of a long change, then how many more there are."""
    more = len(lines) - CARD_LINES
    return [*lines[:CARD_LINES], *([f"… +{more}"] if more > 0 else [])]
