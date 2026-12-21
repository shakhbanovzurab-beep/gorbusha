"""Every showcase request lands in the store's sales and follows its status."""

from decimal import Decimal

from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.contracts.prices import ProductPriceChange
from gorbusha.features.orders.infrastructure.records import Order as PurchaseOrder
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.shop_bot.application.order_prices import OrderPriceSync
from gorbusha.features.shop_bot.contracts.bot import BotUser
from gorbusha.features.shop_bot.infrastructure.records import ShopOrder, ShopOrderItem
from tests.features.shop_bot.support import Step, onboard, showcase, submit
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_bot_request_becomes_a_telegram_sale(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    sc = await showcase(db, with_sales=True)
    buyer = BotUser(771, "buyer", "Иван")
    facts = await sc.customers.touch(sc.account, buyer)
    await sc.customers.update_profile(
        sc.account, facts.id, {"phone": "+79991234567", "address": "Москва, Ленина 1"}
    )
    await submit(sc, Step(771, buyer, 1, text="/start", bot_username="shop_bot_staging"))
    await submit(sc, Step(771, buyer, 2, callback="add:p1", message_id=1))
    await submit(sc, Step(771, buyer, 3, callback="cart", message_id=1))
    await submit(sc, Step(771, buyer, 4, callback="checkout", message_id=1))
    await submit(
        sc,
        Step(771, buyer, 5, callback="place", message_id=1, bot_username="shop_bot_staging"),
    )
    order = (await sc.orders.list(sc.account)).items[0]
    assert order.status == "new"

    async with db.transactions.begin(TenancyScope(org_id=sc.account), read_only=True) as session:
        purchases = list(
            await session.scalars(select(PurchaseOrder).where(PurchaseOrder.org_id == sc.account))
        )
    assert purchases == []

    sales = SalesReads(db.transactions)
    page = await sales.page(sc.account, SalesQuery())
    assert len(page.items) == 1
    sale = page.items[0]
    assert sale.external_id == f"shop-order:{order.id}"
    assert (sale.channel, sale.status) == ("telegram", "pending")
    assert (sale.customer, sale.bot_username) == ("Иван", "shop_bot_staging")
    assert (sale.customer_phone, sale.customer_username, sale.customer_address) == (
        "+79991234567",
        "buyer",
        "Москва, Ленина 1",
    )
    assert (sale.total, sale.cost, sale.margin) == (
        Decimal("1000"),
        Decimal("700"),
        Decimal("300"),
    )
    line = sale.items[0]
    assert (line.sku, line.name, line.quantity) == ("A-1", "Phone", 1)
    assert (line.price, line.cost) == (Decimal("1000"), Decimal("700"))

    async with db.transactions.begin(TenancyScope(org_id=sc.account), read_only=True) as session:
        stored = await session.get(ShopOrder, order.id)
        items = list(
            await session.scalars(select(ShopOrderItem).where(ShopOrderItem.order_id == order.id))
        )
    assert stored is not None
    assert (stored.bot_username, stored.customer_username) == ("shop_bot_staging", "buyer")
    assert items[0].cost == Decimal("700")

    for status in ("confirmed", "packed", "shipped", "done"):
        await sc.orders.change_status(sc.account, order.id, status)
    paid = await sales.page(sc.account, SalesQuery())
    assert len(paid.items) == 1
    assert paid.items[0].status == "paid"
    assert paid.items[0].external_id == f"shop-order:{order.id}"
    assert paid.totals.revenue == Decimal("1000")


async def test_a_price_change_reprices_open_requests_and_their_sales(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    sc = await showcase(db, with_sales=True)
    buyer = BotUser(773, "buyer3", "Мария")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(773, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(773, buyer, next_id + 1, callback="cart", message_id=1))
    await submit(sc, Step(773, buyer, next_id + 2, callback="checkout", message_id=1))
    await submit(sc, Step(773, buyer, next_id + 3, callback="place", message_id=1))
    order = (await sc.orders.list(sc.account)).items[0]

    await OrderPriceSync(db.transactions, sc.ports).product_prices_changed(
        sc.account,
        (ProductPriceChange("A-1", Decimal("800"), Decimal("1150")),),
    )
    changed = await sc.orders.get(sc.account, order.id)
    assert (changed.total, changed.items[0].price) == (Decimal("1150"), Decimal("1150"))
    sale = (await SalesReads(db.transactions).page(sc.account, SalesQuery())).items[0]
    assert (sale.total, sale.cost, sale.margin) == (
        Decimal("1150"),
        Decimal("800"),
        Decimal("350"),
    )
    assert (sale.items[0].price, sale.items[0].cost) == (Decimal("1150"), Decimal("800"))

    await sc.orders.change_status(sc.account, order.id, "confirmed")
    confirmed = (await SalesReads(db.transactions).page(sc.account, SalesQuery())).items[0]
    assert confirmed.total == Decimal("1150")


async def test_a_cancelled_request_becomes_a_refunded_sale(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    sc = await showcase(db, with_sales=True)
    buyer = BotUser(772, "buyer", "Анна")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(772, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(772, buyer, next_id + 1, callback="cart", message_id=1))
    await submit(sc, Step(772, buyer, next_id + 2, callback="checkout", message_id=1))
    await submit(sc, Step(772, buyer, next_id + 3, callback="place", message_id=1))
    order = (await sc.orders.list(sc.account)).items[0]
    await sc.orders.change_status(sc.account, order.id, "cancelled")

    page = await SalesReads(db.transactions).page(sc.account, SalesQuery())
    assert len(page.items) == 1
    assert page.items[0].status == "refunded"
    assert page.items[0].external_id == f"shop-order:{order.id}"
