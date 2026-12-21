"""Replacing a store price list reprices open Telegram requests and their sales."""

from decimal import Decimal
from typing import cast

from redis.asyncio import Redis

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.inventory.application.imports import ImportOptions, StoreProductImports
from gorbusha.features.inventory.contracts.prices import STORE_PRICE_LISTENER
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJobs
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from gorbusha.features.shop_bot.application.order_prices import OrderPriceSync
from gorbusha.features.shop_bot.contracts.bot import BotUser
from tests.features.catalog.intake_bench import code_reader
from tests.features.inventory.test_imports import Jobs, Tasks
from tests.features.shop_bot.support import Step, onboard, showcase, submit
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.unused_objects import UNUSED_OBJECTS


async def test_a_replace_import_reprices_an_open_request_and_its_sale(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, with_sales=True)
    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            PRICE_LIST_READER.bind(code_reader()),
            STORE_PRICE_LISTENER.bind(OrderPriceSync(db.transactions, sc.ports)),
        ]
    )
    imports = StoreProductImports(
        db.transactions,
        directory,
        (UNUSED_OBJECTS, ImportJobs(cast("Redis", Jobs()))),
        Tasks(),
    )
    await imports.import_bytes(
        sc.account,
        "price.csv",
        "Наименование,Артикул,Закупка,Цена продажи,Остаток\nPhone,A-1,700,1000,5\n".encode(),
    )
    buyer = BotUser(781, "buyer5", "Ольга")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(781, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(781, buyer, next_id + 1, callback="cart", message_id=1))
    await submit(sc, Step(781, buyer, next_id + 2, callback="checkout", message_id=1))
    await submit(sc, Step(781, buyer, next_id + 3, callback="place", message_id=1))
    order = (await sc.orders.list(sc.account)).items[0]

    await imports.import_bytes(
        sc.account,
        "price.csv",
        "Наименование,Артикул,Закупка,Цена продажи,Остаток\nPhone,A-1,800,1150,5\n".encode(),
        ImportOptions(replace=True),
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
