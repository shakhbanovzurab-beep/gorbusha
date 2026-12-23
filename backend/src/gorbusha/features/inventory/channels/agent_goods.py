"""`inventory.products` bound to the store's goods: the page's filters and how the goods sell.

The list and its totals are the ones "My products" shows. With `runs_out_days` or `unsold_days`
the server picks the goods by their paid sales, puts the most pressing first and says over which
days it counted, so the model neither divides stock by sales nor works a period out itself.
"""

from dataclasses import dataclass, replace
from http import HTTPStatus
from typing import Final
from uuid import UUID

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import (
    AssortmentFilters,
    AssortmentTotals,
    filter_items,
    totals_of,
)
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.goods_pace import GoodsPace, PaceWindows
from gorbusha.features.inventory.application.markup import MarkupFacts, StoreMarkups
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.channels.agent_goods_specs import Good, GoodPace, Goods, ListGoods
from gorbusha.features.inventory.channels.agent_scope import store_org
from gorbusha.features.inventory.domain.pace import PacedItem
from gorbusha.features.inventory.domain.products import AssortmentItem, own_units

STALE_CURSOR: Final = "store_product_cursor_invalid"


@dataclass(frozen=True, slots=True)
class _Told:
    """What a list says besides its goods and totals."""

    next_cursor: str | None = None
    compact: str | None = None
    windows: str | None = None


def _good(item: AssortmentItem, pace: GoodPace | None = None) -> Good:
    return Good(
        id=item.id, product_id=item.product_id, sku=item.sku, name=item.name,
        supplier=item.supplier_name, source=item.source, category=item.category,
        purchase_price=item.purchase_price, retail_price=item.retail_price,
        stock=item.stock, supplier_stock=item.stock - own_units(item),
        sold_all_time=item.sold, pace=pace,
    )  # fmt: skip


def _goods(goods: list[Good], totals: AssortmentTotals, markup: MarkupFacts, told: _Told) -> Goods:
    """The list as the model reads it, with the size and value of everything that matched."""
    return Goods(
        goods=goods, compact=told.compact, windows=told.windows, next_cursor=told.next_cursor,
        total=totals.count, units=totals.units, supplier_units=totals.supply_units,
        purchase_value=totals.purchase_value, retail_value=totals.retail_value,
        default_markup_kind=markup.kind, default_markup_value=markup.value,
    )  # fmt: skip


def _lines(items: list[AssortmentItem]) -> str:
    return "\n".join(f"{item.sku}\t{item.name}" for item in items)


def _windows(windows: PaceWindows) -> str:
    told = f"sold_30_days {windows.pace_from} to {windows.today}"
    if windows.unsold_since is None:
        return told
    return f"no paid sale {windows.unsold_since} to {windows.today}; {told}"


def _row(good: PacedItem) -> str:
    return str(good.item.product_id or good.item.id or good.item.sku)


def _page(
    goods: tuple[PacedItem, ...], limit: int, cursor: str | None
) -> tuple[tuple[PacedItem, ...], str | None]:
    """The page after the row the cursor names; a row that left the list is a stale cursor."""
    rows = [_row(good) for good in goods]
    if cursor is not None and cursor not in rows:
        raise AppError(STALE_CURSOR, HTTPStatus.UNPROCESSABLE_ENTITY)
    start = 0 if cursor is None else rows.index(cursor) + 1
    page = goods[start : start + limit]
    return page, _row(page[-1]) if page and start + limit < len(goods) else None


class GoodsList:
    """The read behind `inventory.products`."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        parts: tuple[StoreProducts, StoreCategories, StoreMarkups],
        pace: GoodsPace,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._products, self._categories, self._markups = parts
        self._pace = pace

    async def read(self, arguments: ListGoods, context: ToolContext) -> ToolResult[Goods]:
        """One page of the goods that fit, or all of them as compact lines."""
        org = await store_org(self._transactions, self._ports, context)
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        category = (arguments.category or "").strip()
        filters = AssortmentFilters(
            query=arguments.query,
            stock=arguments.stock,
            category=category,
            uncategorized=arguments.category is not None and not category,
            limit=arguments.limit,
            cursor=arguments.cursor,
        )
        markup = await self._markups.get(org)
        try:
            if arguments.runs_out_days is not None or arguments.unsold_days is not None:
                return ToolResult(await self._by_pace(org, arguments, filters, markup))
            if arguments.view == "compact":
                items = await self._fitting(org, filters)
                return ToolResult(
                    _goods([], totals_of(items), markup, _Told(compact=_lines(items)))
                )
            page = await self._products.list(org, filters)
        except AppError as error:
            if error.code == STALE_CURSOR:
                return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="cursor")
            raise
        goods = [_good(item) for item in page.items]
        return ToolResult(_goods(goods, page.totals, markup, _Told(next_cursor=page.next_cursor)))

    async def _fitting(self, org: UUID, filters: AssortmentFilters) -> list[AssortmentItem]:
        """Every good that fits the filters, a category with its subcategories."""
        if filters.category:
            keys = await self._categories.subtree_keys(org, filters.category)
            filters = replace(filters, category_keys=keys)
        return filter_items(await self._products.assortment(org), filters)

    async def _by_pace(
        self, org: UUID, arguments: ListGoods, filters: AssortmentFilters, markup: MarkupFacts
    ) -> Goods:
        picked, windows = await self._pace.pick(
            org,
            await self._fitting(org, filters),
            runs_out_days=arguments.runs_out_days,
            unsold_days=arguments.unsold_days,
        )
        found = [good.item for good in picked]
        if arguments.view == "compact":
            told = _Told(compact=_lines(found), windows=_windows(windows))
            return _goods([], totals_of(found), markup, told)
        shown, following = _page(picked, arguments.limit, arguments.cursor)
        goods = [_good(good.item, self._pace_of(good)) for good in shown]
        told = _Told(next_cursor=following, windows=_windows(windows))
        return _goods(goods, totals_of(found), markup, told)

    def _pace_of(self, good: PacedItem) -> GoodPace:
        arrived = good.item.delivered_at
        return GoodPace(
            sold_30_days=good.recent,
            days_left=good.days_left,
            last_sold=good.last_sold,
            delivered=None if arrived is None else self._pace.day_of(arrived),
        )
