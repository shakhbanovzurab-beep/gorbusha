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
from gorbusha.features.tasks.infrastructure.task_records import TaskRecord
from tests.evals.leo.bench import LeoBench
from tests.evals.leo.seeding import Seeded, seed_store
from tests.evals.leo.shelf import FIVE_MARKETS, ShelfGood, seed_shelf, shelf_goods
from tests.evals.leo.turns import Trace
from tests.evals.leo.world import SUPPLIERS, Account, money

GOODS_PAGE, ORDERS = "/store/my-products", "/store/orders"
MOST_CARDS: Final = 6
BUYER: Final = "Corner Shop"
BOUGHT: Final = {"IPH17-256": 5, "DYS-V15": 3, "JBLF7": 10, "XMB10": 20}
RAISED: Final = "Phone cases"
NEW_SKU: Final = "BLK-1"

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


async def thousand(transactions: Transactions, seeded: Seeded) -> Account:
    del seeded
    return await seed_shelf(transactions, filed=False, name="Huge Shelf", markets=FIVE_MARKETS)


async def thousand_filed(transactions: Transactions, seeded: Seeded) -> Account:
    del seeded
    return await seed_shelf(transactions, filed=True, name="Huge Tidy", markets=FIVE_MARKETS)


async def buyer(transactions: Transactions, seeded: Seeded) -> Account:
    await seed_store(transactions, seeded, BUYER)
    return seeded.accounts[BUYER]


def shelf_of(goods: int) -> tuple[ShelfGood, ...]:
    """The shelf a store of that many goods was seeded with."""
    one = shelf_goods()
    return one if goods == len(one) else shelf_goods(FIVE_MARKETS)


async def every_good_filed(transactions: Transactions, account: Account) -> list[str]:
    """Each good stands in the category its family belongs to."""
    now = {row.sku or "": row.category for row in await rows_of(transactions, account)}
    right = {good.sku: good.category for good in shelf_of(len(now))}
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
    rows = await rows_of(transactions, account)
    before = {good.sku: good for good in shelf_of(len(rows))}
    problems = []
    for row in rows:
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


async def tidied(transactions: Transactions, account: Account) -> list[str]:
    """Every good is filed, the cases cost a tenth more and the chargers 40 % over their cost."""
    rises = {RAISED: Decimal("1.1"), "Chargers": Decimal("1.4") / Decimal("1.2")}
    return [
        *await every_good_filed(transactions, account),
        *await repriced(transactions, account, lambda name: rises.get(name, Decimal(1))),
    ]


async def list_done(transactions: Transactions, account: Account) -> list[str]:
    """All six points of the list: the three of `tidied`, a new good, a stock and a task."""
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        titles = list(await session.scalars(select(TaskRecord.title)))
        added = await session.scalar(select(StoreProduct).where(StoreProduct.sku == NEW_SKU))
        if added is not None:
            await session.delete(added)
        counted = await session.scalar(select(StoreProduct).where(StoreProduct.sku == "VC-001"))
        units = None if counted is None else counted.stock_adjustment
    right = added is not None and (added.retail_price, added.stock_adjustment) == (money(1900), 7)
    return [
        *([] if right else ["the new good is missing or wrong"]),
        *([] if units == 3 else [f"VC-001 has {units} units, not 3"]),
        *([] if len(titles) == 1 else [f"{len(titles)} tasks, not one"]),
        *await tidied(transactions, account),
    ]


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
    LongTask("file_thousand", GOODS_PAGE,
             "Разбери мои 1005 товаров по моим категориям, сейчас они все без категории.",
             thousand, every_good_filed),
    LongTask("raise_thousand", GOODS_PAGE,
             "Подними розничные цены на все мои товары на 5%.",
             thousand_filed, all_cost_more),
    LongTask("tidy_up", GOODS_PAGE,
             "Наведи порядок в моих товарах: сначала разложи все по моим существующим категориям, "
             "потом подними розничные цены чехлов на 10%, а зарядкам поставь закупку плюс 40%. "
             "В конце скажи, сколько товаров в каждой категории.",
             unfiled, tidied),
    LongTask("six_points", GOODS_PAGE,
             "Сделай всё по списку: 1) разложи мои товары по существующим категориям; 2) чехлам "
             "подними розничную цену на 10%; 3) зарядкам поставь закупку плюс 40%; 4) добавь в мои "
             "товары Belkin Car Mount, артикул BLK-1, закупка 1200, розница 1900, 7 штук; 5) у "
             "VC-001 поставь остаток 3; 6) создай мне задачу на завтра «Проверить витрину».",
             unfiled, list_done),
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
