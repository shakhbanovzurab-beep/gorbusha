"""The store's own categories take the suppliers' goods, and the store corrects them (ADR 0128)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.application.supply_shelf import (
    ShelfFilters,
    ShelfMove,
    ShelfPage,
    SupplyShelf,
)
from gorbusha.features.inventory.domain.placement import Doubt
from tests.features.inventory.test_products import category_service
from tests.features.shop_bot.supply_world import OnDemand, open_on_demand, whale
from tests.harness.database_access import DatabaseAccess

PRO, PLAIN = "iPhone 18 Pro 256GB Black", "iPhone 18 256GB White"
VACUUM = "Dyson V15 Detect"


async def shelf_of(world: OnDemand, *, unplaced: bool = False, query: str = "") -> ShelfPage:
    shelf = SupplyShelf(world.db.transactions, world.trade.ports)
    return await shelf.read(world.store, ShelfFilters(query, unplaced), None, 50)


async def move(world: OnDemand, change: ShelfMove) -> int:
    return await SupplyShelf(world.db.transactions, world.trade.ports).move(world.store, change)


async def placed(world: OnDemand) -> dict[str, str]:
    return {item.name: item.category for item in await world.goods()}


async def test_goods_take_the_store_s_categories_and_bring_none(db: DatabaseAccess) -> None:
    for name in (PRO, PLAIN, VACUUM):
        await whale(db, name=name)
    world = await open_on_demand(db)
    assert set((await placed(world)).values()) == {""}
    categories = category_service(db)
    apple = await categories.create(world.store, "Apple")
    phones = await categories.create(world.store, "iPhone", apple.id)
    assert await placed(world) == {PRO: "iPhone", PLAIN: "iPhone", VACUUM: ""}
    # Новая точная категория, переименование и перенос действуют сразу, без раскладки заново.
    await categories.create(world.store, "iPhone 18 Pro", phones.id)
    assert (await placed(world))[PRO] == "iPhone 18 Pro"
    await categories.rename(world.store, "iPhone", "Apple iPhone")
    assert (await placed(world))[PLAIN] == "Apple iPhone"
    names = {item.name for item in await categories.list(world.store)}
    assert names == {"Apple", "Apple iPhone", "iPhone 18 Pro"}


async def test_the_desk_shows_the_unplaced_first_and_counts_goods(db: DatabaseAccess) -> None:
    for name in (PRO, VACUUM):
        await whale(db, name=name)
    world = await open_on_demand(db)
    await category_service(db).create(world.store, "Смартфоны")
    page = await shelf_of(world)
    assert [(item.name, item.unplaced, item.doubt) for item in page.items] == [
        (VACUUM, True, Doubt.NOTHING),
        (PRO, False, None),
    ]
    assert (page.placed_goods, page.unplaced_goods) == (1, 1)
    assert [item.name for item in (await shelf_of(world, unplaced=True)).items] == [VACUUM]
    assert [item.name for item in (await shelf_of(world, query="iphone")).items] == [PRO]


async def test_a_correction_reaches_one_model_or_the_whole_line(db: DatabaseAccess) -> None:
    for name in (PRO, PLAIN):
        await whale(db, name=name)
    world = await open_on_demand(db)
    categories = category_service(db)
    await categories.create(world.store, "Смартфоны")
    flagships = await categories.create(world.store, "Витрина")
    models = {item.name: item for item in (await shelf_of(world)).items}
    line = models[PRO].line
    assert line is not None
    assert models[PRO].line_goods == 2

    only = ShelfMove(subjects=(models[PRO].subject,), category_id=flagships.id)
    assert await move(world, only) == 1
    assert await placed(world) == {PRO: "Витрина", PLAIN: "Смартфоны"}
    corrected = {item.name: (item.origin, item.rule) for item in (await shelf_of(world)).items}
    assert corrected == {PRO: ("rule", models[PRO].subject), PLAIN: ("tree", None)}

    assert await move(world, ShelfMove(subjects=(line,), category_id=flagships.id)) == 2
    # Правило действует и на то, что поставщики привезут позже.
    await whale(db, name="iPhone 17 128GB Black")
    assert set((await placed(world)).values()) == {"Витрина"}
    assert {item.rule for item in (await shelf_of(world)).items} == {line}

    assert await move(world, ShelfMove(subjects=(line,), automatic=True)) == 3
    assert set((await placed(world)).values()) == {"Смартфоны"}


async def test_one_good_moves_alone_and_may_stay_without_a_category(db: DatabaseAccess) -> None:
    await whale(db)
    world = await open_on_demand(db)
    await category_service(db).create(world.store, "Смартфоны")
    sku = (await world.only()).sku
    await move(world, ShelfMove(skus=(sku,)))
    assert (await world.only()).category == ""
    page = await shelf_of(world)
    # «Без категории» решил магазин: это ответ, а не пробел.
    assert (page.items[0].unplaced, page.items[0].origin, page.unplaced_goods) == (
        False, "store", 0,
    )  # fmt: skip
    await move(world, ShelfMove(skus=(sku,), automatic=True))
    assert (await world.only()).category == "Смартфоны"


async def test_a_deleted_category_returns_its_goods_to_the_tree(db: DatabaseAccess) -> None:
    await whale(db)
    world = await open_on_demand(db)
    categories = category_service(db)
    await categories.create(world.store, "Смартфоны")
    shown = await categories.create(world.store, "Витрина")
    subject = (await shelf_of(world)).items[0].subject
    await move(world, ShelfMove(subjects=(subject,), category_id=shown.id))
    assert (await world.only()).category == "Витрина"
    await categories.delete(world.store, "Витрина")
    assert (await world.only()).category == "Смартфоны"


async def test_the_categories_the_broadcast_left_are_offered_and_not_removed(
    db: DatabaseAccess,
) -> None:
    await whale(db)
    world = await open_on_demand(db)
    categories = category_service(db)
    old = await categories.create(world.store, "Смартфоны")
    assert (await shelf_of(world)).leftovers == ()
    await categories.create(world.store, "iPhone")
    found = (await shelf_of(world)).leftovers
    assert [(item.id, item.name) for item in found] == [(old.id, "Смартфоны")]
    assert len(await categories.list(world.store)) == 2


async def test_a_move_to_a_missing_category_or_without_the_tool_is_refused(
    db: DatabaseAccess,
) -> None:
    await whale(db)
    world = await open_on_demand(db)
    sku = (await world.only()).sku
    with pytest.raises(AppError) as missing:
        await move(world, ShelfMove(skus=(sku,), category_id=uuid.uuid4()))
    await world.switch(on=False)
    with pytest.raises(AppError) as off:
        await move(world, ShelfMove(skus=(sku,)))
    assert (missing.value.code, off.value.code) == ("store_category_not_found", "store_supply_off")
