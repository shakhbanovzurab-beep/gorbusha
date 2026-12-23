"""The suppliers' goods in a store's showcase over the real tables (ADR 0125)."""

from decimal import Decimal

from gorbusha.features.inventory.application.bulk_products import BulkEdit, BulkTarget, target_of
from gorbusha.features.inventory.application.supply_desk import DecisionEdit, SupplyChange
from gorbusha.features.inventory.application.supply_goods import SupplyFilters
from gorbusha.features.inventory.domain.products import own_units
from gorbusha.features.inventory.domain.supply import SupplyScope
from gorbusha.features.sales.domain.sales import SaleStatus
from tests.features.shop_bot.supply_world import (
    JAPAN,
    open_on_demand,
    supplier_update,
    whale,
)
from tests.harness.database_access import DatabaseAccess


async def test_ten_of_the_supplier_and_one_of_the_store_show_as_eleven(db: DatabaseAccess) -> None:
    supplier = await whale(db, stock=10)
    world = await open_on_demand(db)
    await world.add_own(1)
    assert (await world.only()).stock == 11
    # Поставщик обновляет остаток раз за разом: число заменяется, а не прибавляется.
    for stock, total in ((10, 11), (10, 11), (4, 5), (0, 1), (12, 13)):
        await supplier_update(db, supplier, stock=stock)
        assert (await world.only()).stock == total


async def test_another_country_is_another_card(db: DatabaseAccess) -> None:
    await whale(db, stock=10, place=JAPAN)
    world = await open_on_demand(db)
    await world.add_own(1)
    assert sorted(item.stock for item in await world.goods()) == [1, 10]


async def test_an_own_good_without_a_country_is_told_which_ones_the_suppliers_have(
    db: DatabaseAccess,
) -> None:
    await whale(db)
    await whale(db, place=JAPAN)
    world = await open_on_demand(db)
    await world.add_own(1, country="")
    own = next(item for item in await world.goods() if item.id is not None)
    assert own.supply is None
    assert own.similar_countries == ("IT", "JP")


async def test_the_price_follows_the_supplier_by_the_general_or_the_individual_markup(
    db: DatabaseAccess,
) -> None:
    supplier = await whale(db, 100_000)
    world = await open_on_demand(db)
    assert (await world.only()).retail_price == Decimal(110_000)
    sku = (await world.only()).sku
    markup = DecisionEdit(price_set=True, markup_percent=Decimal(20))
    assert await world.desk.decide(world.store, (sku,), markup) == 1
    assert (await world.only()).retail_price == Decimal(120_000)
    await supplier_update(db, supplier, price=90_000)
    assert (await world.only()).retail_price == Decimal(108_000)


async def test_the_preferred_supplier_stands_alone_in_the_showcase(db: DatabaseAccess) -> None:
    cheap, dear = await whale(db, 100_000, 3), await whale(db, 105_000, 8)
    world = await open_on_demand(db)
    first = await world.only()
    assert (first.stock, first.purchase_price) == (3, Decimal(100_000))
    overlaps = await world.desk.goods(world.store, SupplyFilters(view="overlaps"), None, 50)
    assert [len(good.offers) for good in overlaps.items] == [2]
    prefer = DecisionEdit(supplier_set=True, supplier_id=dear)
    assert await world.desk.decide(world.store, SupplyFilters(view="overlaps"), prefer) == 1
    assert (await world.only()).stock == 8
    await supplier_update(db, dear, stock=0)
    fallen = await world.only()
    assert fallen.supply is not None
    assert (fallen.supply.supplier_id, fallen.sku) == (cheap, first.sku)


async def test_a_store_takes_all_goods_or_only_the_ones_it_selected(db: DatabaseAccess) -> None:
    supplier = await whale(db)
    await whale(db, name="iPhone 18 256GB White")
    world = await open_on_demand(db)
    assert len(await world.goods()) == 2
    await world.desk.change(world.store, SupplyChange(scope=SupplyScope.SELECTED))
    assert await world.goods() == ()
    show = DecisionEdit(included=True)
    assert await world.desk.decide(world.store, SupplyFilters(query="Pro"), show) == 1
    assert (await world.only()).name == "iPhone 18 Pro 256GB Black"
    off = SupplyChange(suppliers_off=frozenset({supplier}))
    overview = await world.desk.change(world.store, off)
    assert (overview.broadcast, await world.goods()) == (0, ())


async def test_removing_a_position_keeps_it_out_of_the_showcase(db: DatabaseAccess) -> None:
    await whale(db)
    world = await open_on_demand(db)
    await world.add_own(1)
    item = await world.only()
    assert await world.trade.products.bulk_delete(world.store, (target_of(item),)) == 1
    assert await world.goods() == ()


async def test_an_edit_of_the_stock_changes_only_the_store_s_units(db: DatabaseAccess) -> None:
    await whale(db, stock=10)
    world = await open_on_demand(db)
    await world.add_own(1)
    item = await world.only()
    await world.trade.products.bulk_update(world.store, (target_of(item),), BulkEdit(stock=3))
    changed = await world.only()
    assert (changed.stock, own_units(changed)) == (13, 3)


async def test_a_broadcast_good_takes_a_category_and_a_markup_in_bulk(db: DatabaseAccess) -> None:
    await whale(db)
    world = await open_on_demand(db)
    item = await world.only()
    assert item.category == "Смартфоны"
    edit = BulkEdit(category="Флагманы", markup_percent=Decimal(30))
    targets = (BulkTarget(supply_sku=item.sku),)
    assert await world.trade.products.bulk_update(world.store, targets, edit) == 1
    changed = await world.only()
    assert (changed.category, changed.retail_price) == ("Флагманы", Decimal(130_000))


async def test_a_sale_before_the_purchase_becomes_a_need_and_settles(db: DatabaseAccess) -> None:
    supplier = await whale(db, stock=10)
    world = await open_on_demand(db)
    sku = (await world.only()).sku
    await world.trade.request(sku)
    need = (await world.needs())[0]
    assert (need.quantity, need.lines[0].supplier_id, need.missing) == (1, supplier, 0)
    await world.trade.sell(sku, 110_000, SaleStatus.PAID, "paid-1")
    assert (await world.only()).stock == 9
    assert (await world.needs())[0].quantity == 2
    order = await world.order(supplier, 2)
    await supplier_update(db, supplier, reserved=2)
    assert await world.needs() == ()
    assert (await world.only()).stock == 8 + 0
    await supplier_update(db, supplier, stock=8, reserved=0)
    await world.set_status(order, "delivered")
    settled = await world.only()
    # Одна единица отдана покупателю, вторая лежит для неоплаченной заявки.
    assert (own_units(settled), settled.stock) == (1, 9)
    assert await world.needs() == ()


async def test_a_need_no_supplier_covers_stays_visible_after_the_good_is_gone(
    db: DatabaseAccess,
) -> None:
    supplier = await whale(db, stock=1)
    world = await open_on_demand(db)
    await world.sell_paid((await world.only()).sku)
    await supplier_update(db, supplier, stock=0)
    need = (await world.needs())[0]
    assert (need.quantity, need.lines, need.missing) == (1, (), 1)
    off = SupplyChange(suppliers_off=frozenset({supplier}))
    await world.desk.change(world.store, off)
    assert [item.missing for item in await world.needs()] == [1]


async def test_the_switch_neither_invents_nor_loses_what_the_store_owes(
    db: DatabaseAccess,
) -> None:
    supplier = await whale(db, stock=10)
    world = await open_on_demand(db)
    await world.sell_paid((await world.only()).sku)
    await world.switch(on=False)
    assert await world.goods() == ()
    await world.switch(on=True)
    assert (await world.needs())[0].quantity == 1
    order = await world.order(supplier, 1, "delivered")
    assert await world.needs() == ()
    # Удалённый из списка доставленный заказ не превращает проданную единицу в долг.
    await world.forget_order(order)
    assert await world.needs() == ()


async def test_sales_made_before_the_tool_are_not_goods_to_buy(db: DatabaseAccess) -> None:
    await whale(db, stock=10)
    world = await open_on_demand(db)
    await world.switch(on=False)
    await world.add_own(1)
    for index in range(3):
        await world.sell_paid("MY-1", f"old-{index}")
    await world.switch(on=True)
    item = await world.only()
    assert (own_units(item), item.stock) == (0, 10)
    assert await world.needs() == ()


async def test_switching_off_returns_the_own_goods_as_they_were(db: DatabaseAccess) -> None:
    await whale(db)
    world = await open_on_demand(db)
    await world.add_own(4)
    await world.sell_paid("MY-1")
    assert (await world.only()).stock == 13
    await world.switch(on=False)
    alone = await world.only()
    assert (alone.stock, alone.supply) == (3, None)


async def test_one_store_s_choices_do_not_reach_another(db: DatabaseAccess) -> None:
    await whale(db)
    first, second = await open_on_demand(db), await open_on_demand(db)
    sku = (await first.only()).sku
    await first.desk.decide(first.store, (sku,), DecisionEdit(included=False))
    assert await first.goods() == ()
    assert (await second.only()).stock == 10
