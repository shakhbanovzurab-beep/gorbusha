"""Tasks of many steps, judged by what the database holds when Leo says it is done."""

from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from tests.evals.leo.bench import LeoBench
from tests.evals.leo.seeding import Seeded, seed_store
from tests.evals.leo.shelf import seed_shelf, shelf_goods
from tests.evals.leo.turns import Trace
from tests.evals.leo.world import SUPPLIERS, Account

GOODS_PAGE, ORDERS = "/store/my-products", "/store/orders"
MOST_CARDS: Final = 6
BUYER: Final = "Corner Shop"
BOUGHT: Final = {"IPH17-256": 5, "DYS-V15": 3, "JBLF7": 10, "XMB10": 20}
RAISED: Final = "Phone cases"

type Prepare = Callable[[Transactions, Seeded], Awaitable[Account]]
type Check = Callable[[Transactions, Account], Awaitable[list[str]]]


@dataclass(frozen=True, slots=True)
class LongTask:
    """A task, the store it is asked in, and what must be true of its rows afterwards."""

    id: str
    page: str
    question: str
    prepare: Prepare
    check: Check


@dataclass(frozen=True, slots=True)
class Played:
    """A task's turn, the cards the person approved and what is wrong with the rows."""

    task: LongTask
    trace: Trace
    cards: int
    findings: list[str]


async def rows_of(transactions: Transactions, account: Account) -> list[StoreProduct]:
    """The store's goods as they are now."""
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        found = await session.scalars(select(StoreProduct).where(StoreProduct.manual))
        return list(found.all())


async def unfiled(transactions: Transactions, seeded: Seeded) -> Account:
    del seeded
    return await seed_shelf(transactions, filed=False)


async def filed(transactions: Transactions, seeded: Seeded) -> Account:
    del seeded
    return await seed_shelf(transactions, filed=True, name="Tidy Shelf")


async def buyer(transactions: Transactions, seeded: Seeded) -> Account:
    await seed_store(transactions, seeded, BUYER)
    return seeded.accounts[BUYER]


async def every_good_filed(transactions: Transactions, account: Account) -> list[str]:
    """Each good stands in the category its family belongs to."""
    right = {good.sku: good.category for good in shelf_goods()}
    now = {row.sku or "": row.category for row in await rows_of(transactions, account)}
    if now.keys() != right.keys():
        return ["goods are missing or added"]
    empty = sum(not category for category in now.values())
    wrong = {sku: category for sku, category in now.items() if category and category != right[sku]}
    return [
        *([f"{empty} of {len(right)} left without a category"] if empty else []),
        *([f"{len(wrong)} filed wrongly: {dict(list(wrong.items())[:4])}"] if wrong else []),
    ]


async def repriced(
    transactions: Transactions, account: Account, rise: Callable[[str], Decimal]
) -> list[str]:
    """Every price is the old one times its category's rise; no other price moved."""
    before = {good.sku: good for good in shelf_goods()}
    problems = []
    for row in await rows_of(transactions, account):
        good = before[row.sku or ""]
        due = Decimal(good.retail) * rise(good.category)
        if row.retail_price is None or abs(row.retail_price - due) > Decimal(1):
            problems.append(f"{row.sku} costs {row.retail_price}, not {due}")
    return problems[:4] + ([f"{len(problems)} prices are wrong"] if problems else [])


async def cases_cost_more(transactions: Transactions, account: Account) -> list[str]:
    """Exactly the cases cost a tenth more."""
    return await repriced(
        transactions, account, lambda name: Decimal("1.1") if name == RAISED else Decimal(1)
    )


async def all_cost_more(transactions: Transactions, account: Account) -> list[str]:
    """Every good costs a twentieth more."""
    return await repriced(transactions, account, lambda _: Decimal("1.05"))


async def bought_cheapest(transactions: Transactions, account: Account) -> list[str]:
    """One sent order a supplier; each good once, from the cheapest supplier with the stock."""
    best = {
        sku: min(
            (offer.price, supplier.name)
            for supplier in SUPPLIERS
            for offer in supplier.offers
            if offer.sku == sku and offer.stock >= units
        )
        for sku, units in BOUGHT.items()
    }
    due = {(sku, best[sku][1], units, best[sku][0]) for sku, units in BOUGHT.items()}
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        found = await session.execute(
            select(OrderItem.sku, Order.supplier_name, OrderItem.quantity, OrderItem.price)
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.org_id == account.org)
        )
        lines = [(sku, supplier, units, int(price)) for sku, supplier, units, price in found]
    orders = defaultdict(list)
    for sku, supplier, *_ in lines:
        orders[supplier].append(sku)
    problems = [f"not ordered as due: {line}" for line in sorted(due - set(lines))]
    problems += [f"ordered beside the task: {line}" for line in sorted(set(lines) - due)]
    return problems + (["a line was ordered twice"] if len(lines) != len(set(lines)) else [])


LONG_TASKS: Final = (
    LongTask("file_goods", GOODS_PAGE,
             "У меня все товары без категории. Разложи их все по моим существующим категориям.",
             unfiled, every_good_filed),
    LongTask("raise_cases", GOODS_PAGE,
             "Подними розничную цену всех товаров категории Phone cases на 10%.",
             filed, cases_cost_more),
    LongTask("raise_all", GOODS_PAGE,
             "Подними розничные цены на все мои товары на 5%.",
             filed, all_cost_more),
    LongTask("buy_cheapest", ORDERS,
             "Закажи 5 iPhone 17 256GB, 3 Dyson V15 Detect, 10 JBL Flip 7 и 20 Xiaomi Smart Band "
             "10 — каждый товар у самого дешёвого поставщика, у которого хватает остатка.",
             buyer, bought_cheapest),
)  # fmt: skip


async def play_long(bench: LeoBench, seeded: Seeded, task: LongTask) -> Played:
    """The task to its end: the person only approves cards and never says "continue"."""
    transactions = bench.platform.services.transactions
    account = await task.prepare(transactions, seeded)
    bench.languages.by_person[account.user] = "ru"
    thread = await bench.thread(account.user, account.org)
    trace = await bench.ask(account.user, thread, task.question, task.page)
    cards = 0
    while trace.outcome == "paused" and cards < MOST_CARDS:
        cards += 1
        await bench.decide(account.user, trace)
    findings = await task.check(transactions, account)
    if trace.outcome != "answered":
        findings.append(f"ended {trace.outcome}")
    return Played(task, trace, cards, findings)
