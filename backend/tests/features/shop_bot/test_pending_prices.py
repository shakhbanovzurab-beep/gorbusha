"""Sales awaiting payment follow the store's markup and price list, and only they do."""

from dataclasses import replace
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from gorbusha.features.inventory.domain.products import ManualDraft, ProductPatch
from gorbusha.features.sales.contracts import SaleStatus
from gorbusha.features.shop_bot.application.live_prices import live_lines, live_products
from gorbusha.features.shop_bot.application.order_facts import Checkout
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.shop_bot.trade_world import BUYER, open_trade
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_new_markup_reprices_the_catalogue_the_request_and_its_pending_sale(
    db: DatabaseAccess,
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    order = await trade.request("A-1", 2)

    await trade.percent(20)

    (sale,) = await trade.sales()
    assert (sale.items[0].price, sale.total, sale.cost, sale.margin) == (
        Decimal(1200),
        Decimal(2400),
        Decimal(2000),
        Decimal(400),
    )
    request = await trade.orders.get(trade.store, order.id)
    assert (request.items[0].price, request.total) == (Decimal(1200), Decimal(2400))
    assert (await trade.good("A-1")).retail_price == Decimal(1200)
    assert (await trade.in_bot("A-1")).price == Decimal(1200)


async def test_a_replaced_price_list_keeps_the_markup_and_reprices_pending_sales(
    db: DatabaseAccess,
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    await trade.request("A-1")

    await trade.load("Phone,A-1,2000,5")
    (sale,) = await trade.sales()
    assert (sale.total, sale.cost) == (Decimal(2200), Decimal(2000))

    # Прежняя ошибка: после замены прайса товар застывал на цене и наценку больше не слушал.
    await trade.percent(50)
    (sale,) = await trade.sales()
    assert (sale.total, (await trade.in_bot("A-1")).price) == (Decimal(3000), Decimal(3000))


async def test_paid_and_refunded_sales_keep_their_prices(db: DatabaseAccess) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    paid = await trade.sell("A-1", 777, SaleStatus.PAID, "manual-paid")
    refunded = await trade.sell("A-1", 888, SaleStatus.REFUNDED, "manual-refunded")
    pending = await trade.sell("A-1", 999, SaleStatus.PENDING, "manual-pending")
    order = await trade.request("A-1")
    telegram = next(item for item in await trade.sales() if item.channel == "telegram")
    await trade.manage.change_status(trade.store, telegram.id, SaleStatus.PAID, "")

    await trade.percent(20)
    await trade.load("Phone,A-1,2000,5")

    assert (await trade.sale(paid.id)).total == Decimal(777)
    assert (await trade.sale(refunded.id)).total == Decimal(888)
    assert (await trade.sale(pending.id)).total == Decimal(2400)
    # Оплаченная в кабинете продажа не возвращается к «Ожидает оплаты» из своей заявки.
    settled = await trade.sale(telegram.id)
    assert (settled.status, settled.total) == ("paid", Decimal(1100))
    assert (await trade.orders.get(trade.store, order.id)).total == Decimal(1100)


async def test_a_saved_card_and_an_edited_purchase_price_still_follow_the_markup(
    db: DatabaseAccess,
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    await trade.request("A-1")
    good = await trade.good("A-1")
    assert good.id is not None

    # Карточку сохранили, не тронув цену: форма вернула показанные 1100.
    shown = ProductPatch(
        provided=frozenset({"name", "retail_price"}), name="Phone 2", retail_price=Decimal(1100)
    )
    await trade.products.update(trade.store, good.id, shown)
    await trade.percent(20)
    assert (await trade.sales())[0].total == Decimal(1200)

    dearer = ProductPatch(provided=frozenset({"purchase_price"}), purchase_price=Decimal(3000))
    await trade.products.update(trade.store, good.id, dearer)
    assert (await trade.sales())[0].total == Decimal(3600)
    await trade.percent(10)
    assert (await trade.sales())[0].total == Decimal(3300)


async def test_an_explicit_price_beats_the_markup_and_reaches_the_pending_sale(
    db: DatabaseAccess,
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    await trade.request("A-1")
    good = await trade.good("A-1")
    assert good.id is not None

    own = ProductPatch(provided=frozenset({"retail_price"}), retail_price=Decimal(1990))
    await trade.products.update(trade.store, good.id, own)
    assert (await trade.sales())[0].total == Decimal(1990)

    await trade.percent(30)
    assert (await trade.sales())[0].total == Decimal(1990)


async def test_a_good_missing_from_the_new_list_keeps_its_sale_price(db: DatabaseAccess) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5\nCase,B-2,100,5")
    await trade.percent(10)
    await trade.request("A-1")

    await trade.load("Case,B-2,300,5")
    assert (await trade.sales())[0].total == Decimal(1100)

    draft = ManualDraft(sku="a-1", name="Phone", purchase_price=Decimal(5000), stock=1)
    await trade.products.create_manual(trade.store, draft)
    assert (await trade.sales())[0].total == Decimal(5500)


async def test_an_unknown_purchase_price_keeps_the_cost_of_the_sale(db: DatabaseAccess) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1500,5", header="Наименование,Артикул,Цена продажи,Остаток")
    sale = await trade.sell("a-1", 1000, SaleStatus.PENDING, "manual-lower-case")

    await trade.percent(10)

    kept = await trade.sale(sale.id)
    assert (kept.total, kept.cost) == (Decimal(1500), Decimal(1))


async def test_another_store_with_the_same_sku_is_left_alone(db: DatabaseAccess) -> None:
    trade, other = await open_trade(db), await open_trade(db)
    for store in (trade, other):
        await store.load("Phone,A-1,1000,5")
        await store.percent(10)
        await store.request("A-1")

    await trade.percent(50)

    assert (await trade.sales())[0].total == Decimal(1500)
    assert (await other.sales())[0].total == Decimal(1100)


async def test_a_failed_repricing_leaves_the_markup_and_the_sales_as_they_were(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    await trade.request("A-1")
    connection = run_slot.claimed.connection
    await connection.execute(
        "ALTER TABLE sales ADD CONSTRAINT sales_frozen CHECK (total < 1150) NOT VALID"
    )
    try:
        with pytest.raises(IntegrityError):
            await trade.percent(20)
    finally:
        await connection.execute("ALTER TABLE sales DROP CONSTRAINT sales_frozen")

    markup = await trade.markups.get(trade.store)
    assert markup is not None
    assert markup.value == Decimal(10)
    assert (await trade.sales())[0].total == Decimal(1100)
    assert (await trade.in_bot("A-1")).price == Decimal(1100)


async def test_a_request_read_before_a_new_markup_is_placed_at_the_new_price(
    db: DatabaseAccess,
) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    stale = await trade.in_bot("A-1")
    customer = await trade.customers.touch(trade.store, BUYER)
    await trade.carts.add(trade.store, customer.id, stale)

    await trade.percent(20)
    order = await trade.orders.place(
        trade.store,
        customer,
        Checkout("Иван", "+79990000000", "Москва"),
        products={stale.ref: stale},
    )

    assert order.total == Decimal(1200)
    assert (await trade.sales())[0].total == Decimal(1200)


async def test_the_basket_and_the_favorites_show_the_current_price(db: DatabaseAccess) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    saved = await trade.in_bot("A-1")
    customer = await trade.customers.touch(trade.store, BUYER)
    await trade.carts.add(trade.store, customer.id, saved, 2)
    gone = replace(saved, ref="gone", price=Decimal(5))

    await trade.percent(20)

    lines = await trade.carts.lines(trade.store, customer.id)
    (line,) = await live_lines(trade.catalog, trade.store, AccountKind.STORE, lines)
    assert (line.price, line.total) == (Decimal(1200), Decimal(2400))
    shown = await live_products(trade.catalog, trade.store, AccountKind.STORE, (saved, gone))
    assert [item.price for item in shown] == [Decimal(1200), Decimal(5)]
