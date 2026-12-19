"""Leo creates, nests and deletes subcategories through the inventory category tools."""

from decimal import Decimal

from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.channels.agent_category_specs import (
    CategoryArgs,
    DeleteCategory,
    ListCategories,
)
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess


async def test_leo_nests_lists_reparents_filters_and_deletes_a_subtree(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    root = await categories.create(store, "Смартфоны")
    other = await categories.create(store, "Аксессуары")
    tools, call = Tools(db), context(user, store)

    existing = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="create", name="Смартфоны"),
        call,
        "nested:noop-create",
    )
    same_parent = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="reparent", name="Смартфоны", parent=""),
        call,
        "nested:noop-parent",
    )
    empty_move = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="move", name="Смартфоны", destination="Аксессуары"),
        call,
        "nested:noop-move",
    )
    assert (existing.changed, same_parent.changed, empty_move.changed) == (False, False, False)
    nested = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="create", name="Apple", parent="Смартфоны"),
        call,
        "nested:1",
    )
    await products(db).create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Phone",
            category="Apple",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    listed = await tools.read("inventory.categories").run(ListCategories(), call)
    after_nesting = {item.name: item for item in await categories.list(store)}
    planned_markup = await tools.write("inventory.edit_category").plan(
        CategoryArgs(action="markup", name="Смартфоны", markup_percent=Decimal("10")), call
    )
    marked = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="markup", name="Смартфоны", markup_percent=Decimal("10")),
        call,
        "nested:2",
    )
    moved = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="reparent", name="Apple", parent="Аксессуары"),
        call,
        "nested:3",
    )
    reparented = {item.name: item for item in await categories.list(store)}
    top = await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="reparent", name="Apple", parent=""),
        call,
        "nested:4",
    )
    at_top = {item.name: item for item in await categories.list(store)}
    delete_plan = await tools.write("inventory.delete_category").plan(
        DeleteCategory(name="Смартфоны"), call
    )
    await tools.apply(
        "inventory.edit_category",
        CategoryArgs(action="reparent", name="Apple", parent="Смартфоны"),
        call,
        "nested:5",
    )
    deleted = await tools.apply(
        "inventory.delete_category", DeleteCategory(name="Смартфоны"), call, "nested:6"
    )

    assert (nested.action, nested.name, nested.goods) == ("create", "Apple", 0)
    assert listed.output is not None
    summaries = {item.name: item for item in listed.output.categories}
    assert (summaries["Apple"].parent, summaries["Apple"].goods) == ("Смартфоны", 1)
    assert (summaries["Смартфоны"].parent, summaries["Смартфоны"].goods) == (None, 1)
    assert after_nesting["Apple"].parent_id == root.id
    assert isinstance(planned_markup, PlannedEffect)
    entries = planned_markup.data.get("entries")
    assert isinstance(entries, list)
    first = entries[0]
    assert isinstance(first, dict)
    assert first["product_id"] is None
    assert len(entries) == 1
    assert marked.goods == 1
    assert (moved.action, moved.name, moved.goods) == ("reparent", "Apple", 0)
    assert reparented["Apple"].parent_id == other.id
    assert (top.action, at_top["Apple"].parent_id) == ("reparent", None)
    assert isinstance(delete_plan, PlannedEffect)
    assert delete_plan.data["goods"] == 0
    assert (deleted.name, deleted.goods) == ("Смартфоны", 1)
    assert {item.name for item in await categories.list(store)} == {"Аксессуары"}
    page = await products(db).list(store, AssortmentFilters(limit=200))
    manual = next(item for item in page.items if item.sku == "M-1")
    assert manual.category == ""
    assert manual.retail_price == Decimal("1100")


async def test_nested_category_actions_reject_bad_parents(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    categories = category_service(db)
    await categories.create(store, "Техника")
    await categories.create(store, "Смартфоны")
    tools, call = Tools(db), context(user, store)
    edit = tools.write("inventory.edit_category")

    self_parent = await edit.plan(
        CategoryArgs(action="reparent", name="Техника", parent="Техника"), call
    )
    missing = await edit.plan(CategoryArgs(action="create", name="Новая", parent="Нет такой"), call)
    extra = await edit.plan(
        CategoryArgs(action="rename", name="Техника", new_name="Другая", parent="Смартфоны"),
        call,
    )
    no_parent = await edit.plan(CategoryArgs(action="reparent", name="Техника"), call)

    assert isinstance(self_parent, ToolError)
    assert (self_parent.code, self_parent.params["fields"]) == (
        ToolErrorCode.INVALID_ARGUMENTS,
        "parent",
    )
    assert isinstance(missing, ToolError)
    assert (missing.code, missing.params["fields"]) == (ToolErrorCode.NOT_FOUND, "parent")
    assert isinstance(extra, ToolError)
    assert extra.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(no_parent, ToolError)
    assert no_parent.code is ToolErrorCode.INVALID_ARGUMENTS
