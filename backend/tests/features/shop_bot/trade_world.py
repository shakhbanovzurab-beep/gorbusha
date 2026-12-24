"""One store's whole trade over the real slices: goods, markup, bot requests and sales.

Nothing between the slices is doubled, so a test sees what the store and its buyer see: a
price list or a markup on one side, the bot's catalogue, the request and the sale on the other.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import cast

from redis.asyncio import Redis

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.market_supply import MarketSupplyReader
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.catalog.contracts.supply import MARKET_SUPPLY
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.imports import ImportOptions, StoreProductImports
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.price_changes import StorePriceReader
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.application.supply_purchases import SupplyRemovals
from gorbusha.features.inventory.contracts.assortment import STORE_ASSORTMENT
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJobs
from gorbusha.features.orders.contracts.inventory import PURCHASE_REMOVALS, STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.application.open_sales import OpenSaleService
from gorbusha.features.sales.application.reads import SaleFacts, SalesQuery, SalesReads
from gorbusha.features.sales.application.repricing import PendingSalePrices
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.sales.contracts.origin import SALE_ORIGINS
from gorbusha.features.sales.contracts.prices import PENDING_SALE_PRICES, STORE_PRICES
from gorbusha.features.sales.domain.sales import SaleChannel, SaleDraft, SaleLine, SaleStatus
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.order_facts import Checkout, OrderFacts
from gorbusha.features.shop_bot.application.order_origin import RequestOrigin
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.contracts.bot import BotUser
from gorbusha.features.shop_bot.contracts.events import SHOP_BOT_EVENTS
from gorbusha.features.shop_bot.domain.products import ShopProduct
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.catalog.intake_bench import code_reader
from tests.features.inventory.test_imports import Jobs, Tasks
from tests.features.shop_bot.support import seed_account
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS

BUYER = BotUser(881, "buyer", "Иван")


@dataclass
class Trade:
    """One store with its services, and the few steps the tests repeat."""

    store: uuid.UUID
    products: StoreProducts
    markups: StoreMarkups
    imports: StoreProductImports
    manage: SalesManage
    ingest: SalesIngest
    reads: SalesReads
    catalog: ShopCatalog
    customers: ShopCustomers
    carts: Carts
    orders: ShopOrders
    ports: PortDirectory

    async def load(self, rows: str, *, header: str = "Наименование,Артикул,Цена,Остаток") -> None:
        """Replace the store's price list with these rows."""
        content = f"{header}\n{rows}\n".encode()
        await self.imports.import_bytes(
            self.store, "price.csv", content, ImportOptions(replace=True)
        )

    async def percent(self, value: int) -> None:
        await self.markups.set(self.store, "percent", Decimal(value))

    async def good(self, sku: str) -> AssortmentItem:
        page = await self.products.list(self.store, AssortmentFilters())
        return next(item for item in page.items if item.sku == sku)

    async def in_bot(self, sku: str) -> ShopProduct:
        """The good as the bot's catalogue shows it now."""
        shown = await self.catalog.all_products(self.store, AccountKind.STORE)
        return next(item for item in shown if item.sku == sku)

    async def request(self, sku: str, quantity: int = 1) -> OrderFacts:
        """A buyer's request from the bot, which becomes a pending sale."""
        product = await self.in_bot(sku)
        customer = await self.customers.touch(self.store, BUYER)
        await self.carts.add(self.store, customer.id, product, quantity)
        return await self.orders.place(
            self.store,
            customer,
            Checkout("Иван", "+79990000000", "Москва"),
            products={product.ref: product},
        )

    async def sell(self, sku: str, price: int, status: SaleStatus, name: str) -> SaleFacts:
        """A sale the store entered in the cabinet."""
        lines = (SaleLine(sku, sku, 1, Decimal(price), Decimal(1)),)
        draft = SaleDraft(name, SaleChannel.MANUAL, status, "", lines)
        return (await self.ingest.record(self.store, draft, name)).sale

    async def sales(self) -> tuple[SaleFacts, ...]:
        return (await self.reads.page(self.store, SalesQuery())).items

    async def sale(self, sale_id: uuid.UUID) -> SaleFacts:
        return next(item for item in await self.sales() if item.id == sale_id)


async def open_trade(db: DatabaseAccess) -> Trade:
    """A fresh store whose slices are bound to each other as composition binds them."""
    store, _ = await seed_account(db)
    ports = PortDirectory()
    outbox = EventOutbox(EventTypes((*SALES_EVENTS, *SHOP_BOT_EVENTS)))
    products = StoreProducts(db.transactions, ports)
    ports.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            PRICE_LIST_READER.bind(code_reader()),
            STORE_ASSORTMENT.bind(StoreAssortmentReader(products)),
            STORE_PRICES.bind(StorePriceReader(ports)),
            PENDING_SALE_PRICES.bind(PendingSalePrices(outbox, ports)),
            OPEN_SALES.bind(OpenSaleService(db.transactions, outbox)),
            SALE_ORIGINS.bind(RequestOrigin(outbox)),
            MARKET_SUPPLY.bind(MarketSupplyReader()),
            PURCHASE_REMOVALS.bind(SupplyRemovals(ports)),
        ]
    )
    return Trade(
        store=store,
        products=products,
        markups=StoreMarkups(db.transactions, ports),
        imports=StoreProductImports(
            db.transactions,
            ports,
            (UNUSED_OBJECTS, ImportJobs(cast("Redis", Jobs()))),
            Tasks(),
        ),
        manage=SalesManage(db.transactions, outbox, ports),
        ingest=SalesIngest(db.transactions, outbox),
        reads=SalesReads(db.transactions),
        catalog=ShopCatalog(ports),
        customers=ShopCustomers(db.transactions),
        carts=Carts(db.transactions),
        orders=ShopOrders(db.transactions, ports=ports),
        ports=ports,
    )
