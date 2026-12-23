"""Writes the trade world into the run's slot, each account's rows in its own scope."""

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import count, cycle
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.market_records import MarketListing, MarkupOverride
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    PriceList,
    ProductOffer,
    Vendor,
)
from gorbusha.features.inventory.infrastructure.records import (
    StoreMarkup,
    StoreProduct,
    StoreProductCategory,
)
from gorbusha.features.orders.infrastructure.records import Order, OrderEvent, OrderItem
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
    SupplierProfile,
)
from tests.evals.leo.world import (
    CHANNELS,
    GOODS,
    NAMES,
    PREVIOUS_DAYS,
    PURCHASES,
    RECENT_DAYS,
    STORES,
    SUPPLIERS,
    UNSETTLED,
    Account,
    Good,
    Purchase,
    Supplier,
    money,
)

BUSINESS = BusinessCalendar.named("Europe/Moscow")
NOON = timedelta(hours=12)
# Путь заказа до его статуса: события пишутся по одному на переход.
PATH = ("sent", "processing", "packed", "shipped", "delivered")


@dataclass
class Seeded:
    """The accounts by name and the supplier's product ids by SKU."""

    accounts: dict[str, Account] = field(default_factory=dict)
    products: dict[tuple[str, str], UUID] = field(default_factory=dict)
    now: datetime = field(default_factory=lambda: datetime.now(UTC))

    def day(self, days_ago: int) -> datetime:
        """Noon of a business day that many days back."""
        return BUSINESS.midnight(BUSINESS.date_of(self.now) - timedelta(days=days_ago)) + NOON


async def seed_world(transactions: Transactions) -> Seeded:
    """The whole world: accounts, the market, the store's goods and sales, the orders."""
    seeded = Seeded()
    for supplier in SUPPLIERS:
        await seed_supplier(transactions, seeded, supplier)
    for name in STORES:
        await seed_store(transactions, seeded, name)
    store = seeded.accounts[STORES[0]]
    async with transactions.begin(TenancyScope(store.user, store.org)) as session:
        seed_goods(session, store)
        await seed_sales(session, seeded, store)
    for number, purchase in enumerate(PURCHASES, start=70001):
        account = seeded.accounts[purchase.store]
        async with transactions.begin(TenancyScope(account.user, account.org)) as session:
            await seed_order(session, seeded, purchase, number)
    return seeded


async def seed_account(
    session: AsyncSession, account: Account, name: str, kind: str, **details: str
) -> None:
    """An organization with its owner, in the account's own scope."""
    session.add(
        Organization(
            id=account.org, slug=f"{kind}-{account.org.hex[:8]}", name=name, kind=kind,
            created_by=account.user, **details,
        )
    )  # fmt: skip
    await session.flush()
    session.add(
        Membership(
            id=uuid4(), org_id=account.org, user_id=account.user, role="owner", job_title="head"
        )
    )


async def seed_person(transactions: Transactions, account: Account) -> Account:
    """Another person of the account, with its head's rights: one asks one question at a time."""
    person = Account(org=account.org)
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        session.add(
            Membership(
                id=uuid4(), org_id=account.org, user_id=person.user, role="admin", job_title="head"
            )
        )
    return person


async def seed_store(transactions: Transactions, seeded: Seeded, name: str) -> None:
    """A store account with its public profile."""
    account = Account()
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        await seed_account(
            session, account, name, "store", city="Moscow", address="Moscow, Example mall, 7",
            contact_name=f"{name} manager", phone="+7 900 000-00-00",
        )  # fmt: skip
        session.add(StoreProfile(org_id=account.org, profile="Consumer electronics"))
    seeded.accounts[name] = account


async def seed_supplier(transactions: Transactions, seeded: Seeded, supplier: Supplier) -> None:
    """A supplier account, its price list, products, offers and market rows."""
    account = Account()
    seeded.accounts[supplier.name] = account
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        await seed_account(
            session, account, supplier.name, "supplier", city=supplier.city,
            contact_name=f"{supplier.name} sales", phone=supplier.phone,
        )  # fmt: skip
        session.add(SupplierProfile(org_id=account.org, min_order=supplier.min_order))
        vendor, prices = uuid4(), uuid4()
        session.add(Vendor(id=vendor, org_id=account.org, name="Asia Source",
                           normalized_name="asia source"))  # fmt: skip
        await session.flush()
        session.add(
            PriceList(
                id=prices, org_id=account.org, vendor_id=vendor, file_name="prices.xlsx",
                file_key=f"evals/{prices.hex}", status="ready", items_count=len(supplier.offers),
                uploaded_at=seeded.day(2), processed_at=seeded.day(2),
            )
        )  # fmt: skip
        await session.flush()
        for offer in supplier.offers:
            product, chosen, name = uuid4(), uuid4(), NAMES[offer.sku]
            brand = name.split(" ", 1)[0]
            category = category_of(offer.sku)
            seeded.products[supplier.name, offer.sku] = product
            session.add(CatalogProduct(id=product, org_id=account.org, key=f"eval|{name.lower()}",
                                       name=name, brand=brand, category=category))  # fmt: skip
            await session.flush()
            session.add(
                ProductOffer(
                    id=chosen, org_id=account.org, product_id=product, price_list_id=prices,
                    vendor_id=vendor, price=money(offer.cost), sale_price=money(offer.price),
                    stock=offer.stock, in_stock=offer.stock > 0, sku=offer.sku,
                )
            )  # fmt: skip
            session.add(
                MarketListing(
                    id=uuid4(), org_id=account.org, product_id=product, best_offer_id=chosen,
                    name=name, brand=brand, category=category, purchase_price=money(offer.cost),
                    sale_price=money(offer.price), stock=offer.stock, sku=offer.sku,
                )
            )  # fmt: skip
            session.add(
                MarkupOverride(
                    org_id=account.org, product_id=product, kind="fixed",
                    value=money(offer.price - offer.cost),
                )
            )  # fmt: skip


def category_of(sku: str) -> str:
    """The market category a supplier files the product under."""
    found = next((good.category for good in GOODS if good.sku == sku), "")
    return {"Smartphones": "smartphones", "Headphones": "audio", "Speakers": "audio",
            "Laptops": "laptops", "Tablets": "tablets"}.get(found, "accessories")  # fmt: skip


def seed_goods(session: AsyncSession, store: Account) -> None:
    """The store's manual goods, its categories and a markup."""
    session.add(StoreMarkup(org_id=store.org, kind="percent", value=money(15)))
    for name in sorted({good.category for good in GOODS if good.category}):
        session.add(StoreProductCategory(id=uuid4(), org_id=store.org, name=name))
    for good in GOODS:
        session.add(
            StoreProduct(
                id=uuid4(), org_id=store.org, product_id=None, sku=good.sku, name=good.name,
                category=good.category, manual=True, purchase_price=money(good.cost),
                retail_price=money(good.retail), stock_adjustment=good.base,
            )
        )  # fmt: skip


async def seed_sales(session: AsyncSession, seeded: Seeded, store: Account) -> None:
    """One sale per unit sold, spread over the window's days and the channels."""
    numbers, channels = count(1), cycle(CHANNELS)
    by_sku = {good.sku: good for good in GOODS}
    planned: list[tuple[Good, str, int, int, int]] = []
    for good in GOODS:
        for period, days in ((good.recent, RECENT_DAYS), (good.previous, PREVIOUS_DAYS)):
            # Начало сдвинуто от товара к товару: иначе все продажи стояли бы в первые дни окна.
            first = int(hashlib.sha256(good.sku.encode()).hexdigest(), 16)
            planned += [
                (good, "paid", days[(first + unit) % len(days)], period.price, period.cost)
                for unit in range(period.units)
            ]
    for sku, status, days_ago in UNSETTLED:
        good = by_sku[sku]
        planned.append((good, status, days_ago, good.recent.price, good.recent.cost))
    lines: list[SaleItem] = []
    for good, status, days_ago, price, cost in planned:
        sale, moment = uuid4(), seeded.day(days_ago)
        session.add(
            Sale(
                id=sale, org_id=store.org, number=f"EV-{next(numbers):05d}",
                channel=next(channels), status=status, customer="Walk-in customer",
                total=money(price), cost=money(cost), margin=money(price - cost),
                occurred_at=moment, created_at=moment, updated_at=moment,
            )
        )  # fmt: skip
        lines.append(
            SaleItem(id=uuid4(), sale_id=sale, org_id=store.org, sku=good.sku, name=good.name,
                     quantity=1, price=money(price), cost=money(cost), created_at=moment)
        )  # fmt: skip
    await session.flush()
    session.add_all(lines)


async def seed_order(
    session: AsyncSession, seeded: Seeded, purchase: Purchase, number: int
) -> None:
    """An order with its lines and the events that led to its status."""
    store, supplier = seeded.accounts[purchase.store], seeded.accounts[purchase.supplier.name]
    order, moment = uuid4(), seeded.day(purchase.days_ago)
    session.add(
        Order(
            id=order, number=f"ORD-{number}", org_id=store.org, supplier_org_id=supplier.org,
            store_name=purchase.store, supplier_name=purchase.supplier.name,
            supplier_phone=purchase.supplier.phone, status=purchase.status,
            payment="paid" if purchase.paid else "pending", created_at=moment, updated_at=moment,
        )
    )  # fmt: skip
    await session.flush()
    for sku, units in purchase.lines:
        offer = purchase.offer(sku)
        session.add(
            OrderItem(
                id=uuid4(), order_id=order, org_id=store.org, supplier_org_id=supplier.org,
                product_id=seeded.products[purchase.supplier.name, sku], name=NAMES[sku], sku=sku,
                quantity=units, price=money(offer.price), cost=money(offer.cost),
                created_at=moment,
            )
        )  # fmt: skip
    cancelled = purchase.status == "cancelled"
    path = ("sent", "cancelled") if cancelled else PATH[: PATH.index(purchase.status) + 1]
    for step, status in enumerate(path):
        session.add(
            OrderEvent(
                id=uuid4(), order_id=order, org_id=store.org, supplier_org_id=supplier.org,
                from_status=path[step - 1] if step else None, to_status=status,
                actor_side="supplier" if step else "store",
                note=purchase.note if status == purchase.status else "",
                created_at=min(moment + timedelta(hours=step), seeded.now),
            )
        )  # fmt: skip
