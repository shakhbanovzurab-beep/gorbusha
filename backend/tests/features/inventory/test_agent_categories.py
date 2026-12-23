"""Leo manages a store's categories and large assortments through the inventory toolset."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.channels.agent_category_specs import (
    CATEGORY,
    DELETE_CATEGORY,
    CategoryArgs,
    DeleteCategory,
    ListCategories,
)
from gorbusha.features.inventory.channels.agent_goods_specs import ListGoods
from gorbusha.features.inventory.channels.agent_specs import (
    EDIT,
    AddGoods,
    EditGoods,
    GoodChange,
    NewItem,
)
from gorbusha.features.inventory.domain.products import ManualDraft
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from tests.features.catalog.catalog_seats import account
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess


def refusal_code(value: object) -> ToolErrorCode:
    assert isinstance(value, ToolError)
    return value.code


async def test_leo_lists_and_manages_categories_with_bulk_goods_actions(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    service = products(db)
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Phone",
            category="Смартфоны",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-2",
            name="Case",
            category="Аксессуары",
            purchase_price=Decimal("200"),
            stock=2,
        ),
    )
    await service.create_manual(store, ManualDraft(sku="M-3", name="Cable", stock=3))
    tools, call = Tools(db), context(user, store)

    listed = await tools.read("inventory.categories").run(ListCategories(), call)
    assert listed.output is not None
    assert listed.output.total == 4
    assert listed.output.uncategorized == 2
    assert {item.name: item.goods for item in listed.output.categories} == {
        "Аксессуары": 1,
        "Смартфоны": 1,
    }

    renamed = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="rename", name="смартфоны", new_name="Телефоны"),
        call,
        "cat:1",
    )
    created = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="create", name="Планшеты"),
        call,
        "cat:2",
    )
    moved = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="move", name="Аксессуары", destination="Телефоны"),
        call,
        "cat:3",
    )
    marked = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="markup", name="Телефоны", markup_percent=Decimal("20")),
        call,
        "cat:4",
    )
    stocked = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="stock", name="Телефоны", stock=5),
        call,
        "cat:5",
    )
    uncategorized = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="move", name="Телефоны", destination=""),
        call,
        "cat:6",
    )
    deleted = await tools.apply(
        "inventory.delete_category", DeleteCategory(name="Планшеты"), call, "cat:7"
    )

    assert (renamed.action, renamed.name, renamed.goods) == ("rename", "Телефоны", 1)
    assert (created.name, created.goods) == ("Планшеты", 0)
    assert (moved.name, moved.goods) == ("Телефоны", 1)
    assert (marked.goods, stocked.goods) == (2, 2)
    assert (uncategorized.name, uncategorized.goods) == ("", 2)
    assert deleted.goods == 0
    page = await service.list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}
    assert by_sku["M-1"].category == ""
    assert by_sku["M-2"].category == ""
    assert by_sku["M-1"].retail_price == Decimal("1200")
    assert by_sku["M-2"].retail_price == Decimal("250")
    assert (by_sku["M-1"].stock, by_sku["M-2"].stock) == (5, 5)
    assert "Планшеты" not in {item.name for item in await category_service(db).list(store)}


async def test_category_writes_validate_names_conflicts_and_the_store_account(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    await categories.create(store, "Телефоны")
    await categories.create(store, "Аксессуары")
    tools, call = Tools(db), context(user, store)
    edit = tools.write("inventory.edit_category")
    delete = tools.write("inventory.delete_category")

    conflict = await edit.plan(
        CategoryArgs(action="rename", name="Телефоны", new_name="аксессуары"), call
    )
    missing = await edit.plan(CategoryArgs(action="rename", name="Нет", new_name="Другое"), call)
    extra = await edit.plan(CategoryArgs(action="create", name="Новая", stock=4), call)
    same_move = await edit.plan(
        CategoryArgs(action="move", name="Телефоны", destination="телефоны"), call
    )
    no_destination = await edit.plan(
        CategoryArgs(action="move", name="Телефоны", destination="Нет такого"), call
    )
    gone = await delete.plan(DeleteCategory(name="Нет такой"), call)

    assert refusal_code(conflict) is ToolErrorCode.CONFLICT
    assert refusal_code(missing) is ToolErrorCode.NOT_FOUND
    assert refusal_code(extra) is ToolErrorCode.INVALID_ARGUMENTS
    assert refusal_code(same_move) is ToolErrorCode.INVALID_ARGUMENTS
    assert refusal_code(no_destination) is ToolErrorCode.NOT_FOUND
    assert refusal_code(gone) is ToolErrorCode.NOT_FOUND
    assert CATEGORY.reversibility is Reversibility.REVERSIBLE
    assert DELETE_CATEGORY.reversibility is Reversibility.IRREVERSIBLE
    assert (CATEGORY.step_detail, DELETE_CATEGORY.step_detail) == ("action", "name")

    supplier, supplier_user = await account(db, "supplier")
    forbidden_read = await tools.read("inventory.categories").run(
        ListCategories(), context(supplier_user, supplier)
    )
    forbidden_write = await edit.plan(
        CategoryArgs(action="create", name="Новая"), context(supplier_user, supplier)
    )
    assert forbidden_read.error is not None
    assert forbidden_read.error.code is ToolErrorCode.FORBIDDEN
    assert isinstance(forbidden_write, ToolError)
    assert forbidden_write.code is ToolErrorCode.FORBIDDEN


async def test_leo_pages_through_more_than_a_thousand_goods_and_bulk_moves_a_category(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    now = datetime.now(UTC)
    rows = []
    for index in range(1_005):
        category = "Смартфоны" if index % 2 else "Аксессуары"
        if index > 1_000:
            category = ""
        rows.append(
            StoreProduct(
                id=uuid.uuid4(),
                org_id=store,
                product_id=None,
                sku=f"L-{index:04d}",
                name=f"Good {index}",
                supplier_name="Склад",
                category=category,
                memory="",
                color="",
                country="",
                stock_adjustment=1,
                manual=True,
                created_at=now,
                updated_at=now,
            )
        )
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        session.add_all(rows)
    tools, call = Tools(db), context(user, store)
    seen: set[str] = set()
    cursor: str | None = None
    pages = 0
    total = 0
    while True:
        page = await tools.read("inventory.products").run(ListGoods(limit=100, cursor=cursor), call)
        assert page.output is not None
        total = page.output.total
        seen.update(item.sku for item in page.output.goods)
        pages += 1
        cursor = page.output.next_cursor
        if cursor is None:
            break
    assert total == 1_006
    assert len(seen) == 1_006
    assert pages == 11

    phones = await tools.read("inventory.products").run(
        ListGoods(category="смартфоны", limit=100), call
    )
    assert phones.output is not None
    assert phones.output.total == 500
    assert all(item.category == "Смартфоны" for item in phones.output.goods)
    uncategorized = await tools.read("inventory.products").run(
        ListGoods(category="", limit=100), call
    )
    assert uncategorized.output is not None
    assert uncategorized.output.total == 5
    assert all(item.category == "" for item in uncategorized.output.goods)

    moved = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="move", name="Смартфоны", destination="Аксессуары"),
        call,
        "large:1",
    )
    assert moved.goods == 500
    page = await tools.read("inventory.products").run(
        ListGoods(category="Аксессуары", limit=100), call
    )
    assert page.output is not None
    assert page.output.total == 1_001
    assert page.output.goods[0].sku != ""


async def test_editing_goods_moves_them_between_categories_and_uncategorized(
    db: DatabaseAccess,
) -> None:
    store, user, product = await seed(db)
    tools, call = Tools(db), context(user, store)
    added = await tools.apply(
        "inventory.add",
        AddGoods(items=[NewItem(sku="M-1", name="Case", category="Аксессуары", stock=2)]),
        call,
        "goods:1",
    )
    assert added.done == 1
    before = await products(db).assortment(store)
    manual = next(item for item in before if item.sku == "M-1")
    assert manual.id is not None
    edit = tools.write("inventory.edit")
    planned = await edit.plan(
        EditGoods(
            changes=[
                GoodChange(product_id=product, category="Телефоны"),
                GoodChange(id=manual.id, category=""),
            ]
        ),
        call,
    )
    assert isinstance(planned, PlannedEffect)
    result = await edit.execute(planned, call, "goods:2")
    assert result.output is not None
    assert result.output.done == 2
    page = await products(db).list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}
    assert by_sku["A-1"].category == "Телефоны"
    assert by_sku["M-1"].category == ""

    # Повторное изменение категории купленного товара с уже существующей строкой настроек.
    planned = await edit.plan(
        EditGoods(changes=[GoodChange(product_id=product, category="Планшеты")]), call
    )
    assert isinstance(planned, PlannedEffect)
    await edit.execute(planned, call, "goods:3")
    page = await products(db).list(store, AssortmentFilters(limit=200))
    assert next(item for item in page.items if item.product_id == product).category == "Планшеты"
    assert EDIT.reversibility is Reversibility.REVERSIBLE
