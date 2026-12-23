"""The trade world Leo is evaluated in: one store, four suppliers, and what is true of them.

Everything is made up. Quantities, prices and days are fixed here, so every expected number is
computed from the same lines the seeding writes and never from an answer. Days are counted back
from today's business day; no sale or order falls on a day near the edge of a 7, 14, 30 or 60
day window, so any reasonable reading of "the last 30 days" gives the same figure.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final
from uuid import UUID, uuid4

RECENT_DAYS: Final = (1, 2, 3, 4, 5, 9, 10, 11, 12, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27)
PREVIOUS_DAYS: Final = tuple(range(33, 57))
CHANNELS: Final = ("retail", "site", "telegram")
STORE: Final = "Gadget Point"


@dataclass(frozen=True, slots=True)
class Period:
    """What a good did in one 30-day window: units, unit price, unit cost."""

    units: int
    price: int
    cost: int

    @property
    def revenue(self) -> int:
        return self.units * self.price

    @property
    def margin(self) -> int:
        return self.units * (self.price - self.cost)


@dataclass(frozen=True, slots=True)
class Good:
    """A good of the store's own assortment and its paid sales."""

    sku: str
    name: str
    category: str
    base: int
    cost: int
    retail: int
    recent: Period
    previous: Period

    @property
    def stock(self) -> int:
        return max(0, self.base - self.recent.units - self.previous.units)


def steady(
    names: tuple[str, str, str], base: int, cost: int, retail: int, units: tuple[int, int]
) -> Good:
    """A good whose price and cost did not move: only units differ."""
    recent, previous = (Period(count, retail, cost) for count in units)
    return Good(*names, base, cost, retail, recent, previous)


GOODS: Final = (
    Good("IPH17-256", "Apple iPhone 17 256GB", "Smartphones", 40, 84000, 90000,
         Period(10, 90000, 84000), Period(10, 90000, 78000)),
    Good("DYS-V15", "Dyson V15 Detect", "Vacuum cleaners", 30, 45000, 52000,
         Period(8, 52000, 45000), Period(8, 60000, 45000)),
    Good("AWSE3", "Apple Watch SE 3", "Wearables", 20, 23500, 22000,
         Period(6, 22000, 23500), Period(6, 26000, 23500)),
    steady(("SGS26-128", "Samsung Galaxy S26 128GB", "Smartphones"), 35, 60000, 70000, (5, 12)),
    steady(("APP3", "Apple AirPods Pro 3", "Headphones"), 45, 15000, 20000, (15, 10)),
    steady(("XMB10", "Xiaomi Smart Band 10", "Wearables"), 30, 3000, 4500, (20, 8)),
    steady(("JBLF7", "JBL Flip 7", "Speakers"), 26, 8000, 11000, (12, 11)),
    steady(("MBA13", "Apple MacBook Air 13 M5", "Laptops"), 9, 110000, 125000, (3, 3)),
    steady(("IPADA", "Apple iPad Air 11", "Tablets"), 16, 60000, 68000, (4, 4)),
    steady(("PS5P", "Sony PlayStation 5 Pro", "Consoles"), 10, 80000, 89000, (2, 2)),
    steady(("DYS-AW", "Dyson Airwrap i.d.", "Beauty"), 12, 45000, 55000, (3, 3)),
    steady(("SQ990", "Samsung HW-Q990F", "Speakers"), 4, 85000, 98000, (1, 1)),
    steady(("XRV20", "Xiaomi Robot Vacuum X20", "Vacuum cleaners"), 30, 31000, 38000, (6, 6)),
    steady(("GOP13", "GoPro Hero 13", "Cameras"), 7, 36000, 44000, (0, 0)),
    steady(("KND-P", "Amazon Kindle Paperwhite", "E-readers"), 12, 13000, 17000, (0, 0)),
    steady(("LGC5-55", "LG OLED C5 55", "TVs"), 2, 110000, 135000, (0, 0)),
    steady(("IPH17P-512", "Apple iPhone 17 Pro 512GB", "Smartphones"), 8, 132000, 145000, (4, 4)),
    steady(("WH1000", "Sony WH-1000XM6", "Headphones"), 10, 29000, 36000, (5, 5)),
    steady(("BAS65", "Baseus 65W Charger", ""), 60, 1500, 2500, (10, 10)),
    steady(("ANK20", "Anker PowerCore 20K", ""), 50, 3000, 4200, (7, 7)),
    steady(("SPG17", "Spigen Case iPhone 17", ""), 100, 700, 1800, (9, 9)),
)  # fmt: skip
# Возвраты и ожидающие продажи магазина: (артикул, статус, дней назад).
UNSETTLED: Final = (
    ("IPH17-256", "refunded", 11), ("JBLF7", "refunded", 16), ("XMB10", "refunded", 20),
    ("MBA13", "pending", 1), ("DYS-AW", "pending", 2),
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Offer:
    """A supplier's row of the market: its price to stores, its own cost, its stock."""

    sku: str
    price: int
    cost: int
    stock: int


@dataclass(frozen=True, slots=True)
class Supplier:
    """One of the four suppliers and what it sells."""

    name: str
    city: str
    phone: str
    min_order: int
    offers: tuple[Offer, ...]


NORTHLINE: Final = Supplier("Northline", "Saint Petersburg", "+7 900 100-10-01", 50000, (
    Offer("IPH17-256", 83500, 80000, 40), Offer("IPH17P-512", 134000, 129000, 10),
    Offer("SGS26-128", 59500, 57000, 30), Offer("APP3", 14900, 13900, 100),
    Offer("JBLF7", 8300, 7600, 35), Offer("MBA13", 109000, 105000, 12),
    Offer("WH1000", 28500, 27000, 40), Offer("IPADA", 59500, 57500, 25),
    Offer("AWSE3", 23000, 21900, 50), Offer("BUDS4", 11000, 10200, 70),
))  # fmt: skip
VOSTOK: Final = Supplier("Vostok Trade", "Vladivostok", "+7 900 200-20-02", 20000, (
    Offer("IPH17-256", 82900, 79500, 25), Offer("IPH17P-512", 133000, 128500, 8),
    Offer("APP3", 15100, 14000, 80), Offer("XMB10", 2900, 2500, 200),
    Offer("DYS-V15", 46900, 43000, 15), Offer("WH1000", 28900, 27200, 12),
    Offer("XRV20", 30900, 28800, 22), Offer("X17T", 41000, 38500, 33),
))  # fmt: skip
MERIDIAN: Final = Supplier("Meridian Import", "Moscow", "+7 900 300-30-03", 30000, (
    Offer("IPH17-256", 81500, 78900, 0), Offer("SGS26-128", 58900, 56400, 45),
    Offer("XMB10", 2950, 2550, 150), Offer("JBLF7", 8100, 7500, 60),
    Offer("DYS-V15", 46000, 42500, 20), Offer("XRV20", 30500, 28500, 30),
))  # fmt: skip
BALTIKA: Final = Supplier("Baltika Electronics", "Kaliningrad", "+7 900 400-40-04", 0, (
    Offer("IPH17-256", 85000, 81000, 60), Offer("IPH17P-512", 135500, 130000, 20),
    Offer("APP3", 14700, 13800, 0), Offer("XMB10", 3050, 2600, 300),
    Offer("JBLF7", 8200, 7550, 0), Offer("MBA13", 108500, 104500, 6),
    Offer("AWSE3", 22800, 21800, 40),
))  # fmt: skip
SUPPLIERS: Final = (NORTHLINE, VOSTOK, MERIDIAN, BALTIKA)
NAMES: Final = {good.sku: good.name for good in GOODS} | {
    "BUDS4": "Samsung Galaxy Buds 4", "X17T": "Xiaomi 17T 256GB",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Purchase:
    """An order of a store to a supplier: lines are `(sku, units)` at the supplier's price."""

    store: str
    supplier: Supplier
    status: str
    days_ago: int
    lines: tuple[tuple[str, int], ...]
    paid: bool = False
    note: str = ""

    def offer(self, sku: str) -> Offer:
        return next(offer for offer in self.supplier.offers if offer.sku == sku)

    @property
    def amount(self) -> int:
        return sum(units * self.offer(sku).price for sku, units in self.lines)

    @property
    def margin(self) -> int:
        return self.amount - sum(units * self.offer(sku).cost for sku, units in self.lines)


NO_STOCK: Final = "Out of stock at the warehouse"
TOO_DEAR: Final = "Found a lower price elsewhere"
PURCHASES: Final = (
    Purchase(STORE, NORTHLINE, "delivered", 40, (("BUDS4", 10),), paid=True),
    Purchase(STORE, VOSTOK, "delivered", 20, (("X17T", 6),), paid=True),
    Purchase(STORE, NORTHLINE, "sent", 1, (("IPH17-256", 5),)),
    Purchase(STORE, VOSTOK, "processing", 3, (("IPH17P-512", 3),)),
    Purchase(STORE, MERIDIAN, "shipped", 5, (("DYS-V15", 4),), paid=True),
    Purchase(STORE, BALTIKA, "cancelled", 10, (("JBLF7", 10),), note=NO_STOCK),
    Purchase(STORE, MERIDIAN, "packed", 4, (("JBLF7", 8),)),
    Purchase("TechnoDom Kazan", NORTHLINE, "delivered", 12, (("IPH17-256", 20), ("APP3", 30))),
    Purchase("Mobile City", NORTHLINE, "shipped", 4, (("SGS26-128", 10),)),
    Purchase("Mobile City", NORTHLINE, "cancelled", 9, (("WH1000", 10),), note=TOO_DEAR),
    Purchase("TechnoDom Kazan", NORTHLINE, "processing", 2, (("MBA13", 4),)),
    Purchase("iStore Ural", NORTHLINE, "delivered", 38, (("IPH17P-512", 5),), paid=True),
    Purchase("TechnoDom Kazan", NORTHLINE, "delivered", 42, (("IPH17-256", 10),), paid=True),
    Purchase("Mobile City", NORTHLINE, "delivered", 35, (("SGS26-128", 15),), paid=True),
)
STORES: Final = (STORE, "TechnoDom Kazan", "Mobile City", "iStore Ural")


@dataclass(frozen=True, slots=True)
class Account:
    """A seeded account and its head."""

    org: UUID = field(default_factory=uuid4)
    user: UUID = field(default_factory=uuid4)


def recent(purchases: tuple[Purchase, ...] = PURCHASES) -> tuple[Purchase, ...]:
    """Orders of the last 30 days that were not cancelled."""
    return tuple(p for p in purchases if p.days_ago < 30 and p.status != "cancelled")


def money(value: int) -> Decimal:
    """A whole number of roubles as the tables keep it."""
    return Decimal(value).quantize(Decimal("0.01"))
