"""Leo works with a store's own goods and markup (ADR 0098 package 4).

The store bought two phones and sold one. Leo lists the goods, sets the phone's retail price
and the units on hand — the correction is worked out from what was bought and sold — adds a
manual item, sets the store markup and removes the manual item; a supplier gets none of it.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.channels.agent_goods_specs import ListGoods
from gorbusha.features.inventory.channels.agent_specs import (
    REMOVE,
    AddGoods,
    EditGoods,
    GoodChange,
    NewItem,
    RemoveGoods,
    SetMarkup,
)
from gorbusha.features.inventory.channels.agent_tools import inventory_tools
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.doubles.business_calendar import MOSCOW
from tests.features.catalog.catalog_seats import account, action_items
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


class Tools:
    """The store's inventory tools, by name."""

    def __init__(self, db: DatabaseAccess) -> None:
        ports = PortDirectory()
        ports.install(
            [
                ACCOUNT_READER.bind(AccountDirectory()),
                STORE_PURCHASES.bind(STORE_PURCHASES_READER),
                STORE_SALES.bind(STORE_SALES_READER),
            ]
        )
        parts = (
            products(db),
            StoreCategories(db.transactions, ports),
            StoreMarkups(db.transactions),
            action_items(),
        )
        self._tools = {
            t.spec.name: t for t in inventory_tools(db.transactions, ports, parts, MOSCOW)
        }

    def read(self, name: str) -> ReadTool[Any, Any]:
        tool = self._tools[name]
        assert isinstance(tool, ReadTool)
        return tool

    def write(self, name: str) -> WriteTool[Any, Any]:
        tool = self._tools[name]
        assert isinstance(tool, WriteTool)
        return tool

    async def apply(self, name: str, arguments: BaseModel, call: ToolContext, key: str) -> Any:  # noqa: ANN401 — ответ инструмента
        tool = self.write(name)
        planned = await tool.plan(arguments, call)
        assert isinstance(planned, PlannedEffect)
        result = await tool.execute(planned, call, key)
        assert result.output is not None
        return result.output


def context(user: uuid.UUID, org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(user, org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30)
    )


def test_only_removing_waits_for_a_card() -> None:
    assert REMOVE.reversibility is Reversibility.IRREVERSIBLE


async def test_leo_prices_counts_adds_marks_up_and_removes_the_store_s_goods(
    db: DatabaseAccess,
) -> None:
    store, user, product = await seed(db)
    tools, call = Tools(db), context(user, store)

    listed = await tools.read("inventory.products").run(ListGoods(), call)
    edit = tools.write("inventory.edit")
    change = GoodChange(product_id=product, retail_price=Decimal(1500), stock=5)
    planned = await edit.plan(EditGoods(changes=[change]), call)
    assert isinstance(planned, PlannedEffect)
    card = await edit.preview(planned, call)
    await edit.execute(planned, call, "a:0")
    case = NewItem(sku="M-1", name="Case", stock=4)
    await tools.apply("inventory.add", AddGoods(items=[case]), call, "b:0")
    await tools.apply("inventory.markup", SetMarkup(kind="percent", value=Decimal(20)), call, "c:0")
    goods = {item.sku: item for item in await products(db).assortment(store)}
    manual = goods["M-1"].id
    assert manual is not None
    removed = await tools.apply("inventory.remove", RemoveGoods(ids=[manual]), call, "d:0")
    after = await products(db).list(store, AssortmentFilters())

    assert listed.output is not None
    assert [(g.sku, g.stock) for g in listed.output.goods] == [("A-1", 1)]
    assert "stock 1 → 5" in str(card.params["lines"])
    assert (goods["A-1"].retail_price, goods["A-1"].stock) == (Decimal(1500), 5)
    assert goods["M-1"].stock == 4
    assert (await StoreMarkups(db.transactions).get(store)).value == Decimal(20)
    assert removed.done == 1
    assert [item.sku for item in after.items] == ["A-1"]


async def test_the_list_says_what_the_whole_stock_is_worth(db: DatabaseAccess) -> None:
    store, user, _product = await seed(db)
    tools, call = Tools(db), context(user, store)
    items = [
        NewItem(sku=sku, name=sku, stock=stock, purchase_price=Decimal(cost), retail_price=price)
        for sku, stock, cost, price in (
            ("M-1", 4, 100, Decimal(150)),
            ("M-2", 3, 1000, Decimal(1100)),
        )
    ]
    await tools.apply("inventory.add", AddGoods(items=items), call, "worth:0")
    goods = tools.read("inventory.products")

    page = await goods.run(ListGoods(query="M-", limit=1), call)
    compact = await goods.run(ListGoods(query="M-", view="compact"), call)

    assert page.output is not None
    assert compact.output is not None
    assert len(page.output.goods) == 1
    # Итог — по всему, что подошло, а не по странице: модель не складывает его сама.
    for output in (page.output, compact.output):
        assert (output.total, output.units) == (2, 7)
        assert (output.purchase_value, output.retail_value) == (Decimal(3400), Decimal(3900))


async def test_repeating_current_values_and_unknown_targets_change_nothing(
    db: DatabaseAccess,
) -> None:
    store, user, product = await seed(db)
    tools, call = Tools(db), context(user, store)
    edit = tools.write("inventory.edit")
    missing_product, missing_row = uuid.uuid4(), uuid.uuid4()

    noop = await edit.plan(
        EditGoods(changes=[GoodChange(product_id=product, category="", stock=1)]), call
    )
    assert isinstance(noop, PlannedEffect)
    unchanged = await edit.execute(noop, call, "noop:1")
    assert unchanged.output is not None
    assert (unchanged.output.done, unchanged.output.changed) == (0, False)

    markup = tools.write("inventory.markup")
    same = await markup.plan(SetMarkup(kind="percent", value=Decimal("0")), call)
    assert isinstance(same, PlannedEffect)
    unchanged_markup = await markup.execute(same, call, "noop:2")
    assert unchanged_markup.output is not None
    assert (unchanged_markup.output.done, unchanged_markup.output.changed) == (0, False)

    refused = await edit.plan(
        EditGoods(
            changes=[
                GoodChange(product_id=missing_product, category="Phones"),
                GoodChange(id=missing_row, stock=3),
                GoodChange(product_id=product, category="Phones"),
            ]
        ),
        call,
    )
    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.NOT_FOUND
    assert refused.params["fields"] == "changes"
    missing = str(refused.params["missing"])
    assert f"changes[0] product_id={missing_product}" in missing
    assert f"changes[1] id={missing_row}" in missing
    assert "changes[2]" not in missing


async def test_a_supplier_has_no_store_goods(db: DatabaseAccess) -> None:
    supplier, user = await account(db, "supplier")
    refused = (
        await Tools(db)
        .write("inventory.markup")
        .plan(SetMarkup(kind="fixed", value=Decimal(100)), context(user, supplier))
    )

    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.FORBIDDEN
