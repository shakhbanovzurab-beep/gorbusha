"""A store with hundreds of goods, for the tasks that take Leo many steps.

Every good's right category follows from the family that made its name, so the final state of
the database is checked against the family and never against what the model said.
"""

from dataclasses import dataclass
from decimal import Decimal
from itertools import product
from typing import Final
from uuid import uuid4

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.infrastructure.records import (
    StoreMarkup,
    StoreProduct,
    StoreProductCategory,
)
from gorbusha.features.workspaces.infrastructure.organization_records import StoreProfile
from tests.evals.leo.seeding import seed_account
from tests.evals.leo.world import Account, money

SHELF: Final = "Big Shelf"
# Рынок стоит в конце названия: одна полка даёт 201 товар, на пяти рынках — 1005.
ONE_MARKET: Final = ("",)
FIVE_MARKETS: Final = ("", " EU", " US", " JP", " KR")


@dataclass(frozen=True, slots=True)
class Family:
    """Goods of one category: their names are every model with every variant."""

    category: str
    prefix: str
    models: tuple[str, ...]
    variants: tuple[str, ...]
    cost: int


FAMILIES: Final = (
    Family("Smartphones", "PH", ("Apple iPhone 16", "Apple iPhone 17", "Samsung Galaxy S26",
           "Samsung Galaxy A57", "Xiaomi 17T", "Google Pixel 11", "Honor Magic 8", "Realme GT 8"),
           ("128GB Black", "128GB White", "256GB Black", "256GB Blue", "512GB Black"), 40000),
    Family("Headphones", "HP", ("Apple AirPods 5", "Apple AirPods Pro 3", "Sony WH-1000XM6",
           "Sony WF-1000XM6", "JBL Tune 780NC", "Marshall Major VI", "Samsung Galaxy Buds 4"),
           ("Black", "White", "Blue", "Beige", "Green"), 12000),
    Family("Laptops", "LT", ("Apple MacBook Air 13 M5", "Apple MacBook Pro 14 M5",
           "ASUS Zenbook 14", "Lenovo Yoga Slim 7", "HP Pavilion 15", "Acer Swift Go 14"),
           ("16/256GB Silver", "16/512GB Grey", "24/512GB Black", "32/1TB Grey"), 90000),
    Family("Tablets", "TB", ("Apple iPad Air 11", "Apple iPad mini 7", "Samsung Galaxy Tab S11",
           "Xiaomi Pad 8"), ("128GB Grey", "256GB Blue", "256GB Silver", "512GB Black"), 45000),
    Family("Smart watches", "SW", ("Apple Watch Series 11", "Apple Watch SE 3",
           "Samsung Galaxy Watch 8", "Garmin Venu 4", "Amazfit GTR 5"),
           ("41mm Black", "41mm Silver", "45mm Black", "45mm Silver"), 22000),
    Family("TVs", "TV", ("LG OLED C5", "Samsung QN90F Neo QLED", "Sony Bravia 8 OLED",
           "Hisense U8Q Mini LED"), ('43"', '55"', '65"', '77"'), 80000),
    Family("Chargers", "CH", ("Anker Nano USB-C Charger", "Baseus GaN5 Charger",
           "Ugreen Nexode Charger", "Apple USB-C Power Adapter"),
           ("20W", "30W", "45W", "65W", "100W"), 1500),
    Family("Phone cases", "CS", ("Spigen Ultra Hybrid Case for iPhone 17",
           "Apple Silicone Case for iPhone 16", "Nillkin Frosted Case for Galaxy S26",
           "UAG Monarch Case for iPhone 17 Pro"), ("Black", "Blue", "Red", "Clear", "Green"), 900),
    Family("Vacuum cleaners", "VC", ("Dyson V15 Detect", "Dyson Gen5 Outsize",
           "Roborock S9 MaxV Robot Vacuum", "Xiaomi Robot Vacuum X20", "Dreame L40 Robot Vacuum"),
           ("White", "Black"), 40000),
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class ShelfGood:
    """One good of the shelf as it was seeded."""

    sku: str
    name: str
    category: str
    cost: int
    retail: int


def shelf_goods(markets: tuple[str, ...] = ONE_MARKET) -> tuple[ShelfGood, ...]:
    """Every good for every market, in a fixed order, its price told from its place."""
    goods: list[ShelfGood] = []
    for family in FAMILIES:
        named = product(markets, family.models, family.variants)
        for place, (market, model, variant) in enumerate(named):
            cost = family.cost + 10 * place
            goods.append(
                ShelfGood(f"{family.prefix}-{place + 1:03d}", f"{model} {variant}{market}",
                          family.category, cost, cost + cost // 5)
            )  # fmt: skip
    return tuple(goods)


async def seed_shelf(
    transactions: Transactions,
    *,
    filed: bool,
    name: str = SHELF,
    markets: tuple[str, ...] = ONE_MARKET,
) -> Account:
    """The store with its categories; its goods filed under them, or all uncategorized."""
    account = Account()
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        await seed_account(
            session, account, name, "store", city="Moscow", address="Moscow, Example street, 1",
            contact_name=f"{name} owner", phone="+7 900 000-00-01",
        )  # fmt: skip
        session.add(StoreProfile(org_id=account.org, profile="Consumer electronics"))
        session.add(StoreMarkup(org_id=account.org, kind="percent", value=Decimal(20)))
        for family in FAMILIES:
            session.add(StoreProductCategory(id=uuid4(), org_id=account.org, name=family.category))
        for good in shelf_goods(markets):
            session.add(
                StoreProduct(
                    id=uuid4(), org_id=account.org, product_id=None, sku=good.sku, name=good.name,
                    category=good.category if filed else "", manual=True, stock_adjustment=10,
                    purchase_price=money(good.cost), retail_price=money(good.retail),
                )
            )  # fmt: skip
    return account
