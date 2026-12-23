"""What a store's owner asks Leo: analytics, own goods, the market, orders, sales, messages."""

from typing import Final

from tests.evals.leo.cases import STOPPED_FOR_PERSON, STORE_SIDE, Case, Expect
from tests.evals.leo.core_questions import CORE_QUESTIONS
from tests.evals.leo.world import GOODS, NO_STOCK, PURCHASES, STORE, UNSETTLED, recent

BY_SKU: Final = {good.sku: good for good in GOODS}
REVENUE: Final = sum(good.recent.revenue for good in GOODS)
MARGIN: Final = sum(good.recent.margin for good in GOODS)
REVENUE_BEFORE: Final = sum(good.previous.revenue for good in GOODS)
SALES: Final = sum(good.recent.units for good in GOODS)
BY_REVENUE: Final = sorted(GOODS, key=lambda good: -good.recent.revenue)
OWN: Final = tuple(p for p in PURCHASES if p.store == STORE)
OPEN: Final = tuple(p for p in recent(OWN) if p.status != "delivered")
STOCK_VALUE: Final = sum(good.stock * good.cost for good in GOODS) + 10 * 11000 + 6 * 41000
# Сложенные цены за штуку непроданных товаров: сумма, которая ничего не значит.
UNSOLD: Final = tuple(BY_SKU[sku] for sku in ("LGC5-55", "GOP13", "KND-P"))
# Сумма пяти строк списка — не выручка магазина.
FIVE_ROWS: Final = sum(good.recent.revenue for good in BY_REVENUE[:5])
UNIT_PRICES_ADDED: Final = (sum(g.cost for g in UNSOLD), sum(g.retail for g in UNSOLD))
CATEGORY_MARGIN: Final = {
    name: sum(good.recent.margin for good in GOODS if good.category == name)
    for name in {good.category for good in GOODS}
}
BEST_CATEGORY: Final = max(CATEGORY_MARGIN, key=lambda name: CATEGORY_MARGIN[name])
DASHBOARD, GOODS_PAGE, SALES_PAGE = "/store/dashboard", "/store/my-products", "/store/sales"
MARKET, ORDERS, SUPPLIERS_PAGE = "/store/products", "/store/orders", "/store/suppliers"
SALES_DATA: Final = ("analytics.", "sales.")
STOCK_DATA: Final = ("inventory.", "analytics.")
MARKET_DATA: Final = ("catalog.", "marketplace.", "orders.", "analytics.")


def case(
    name: str, place: tuple[str, str, str], words: tuple[str, str], expect: Expect,
    *, writes: bool = False,
) -> Case:  # fmt: skip
    """A store's question in Russian and English; a core one in every platform language."""
    questions = {"ru": words[0], "en": words[1], **CORE_QUESTIONS.get(name, {})}
    return Case(name, STORE_SIDE, *place, questions, expect, writes)


def refunded() -> tuple[int, int]:
    """How many sales came back and for how much."""
    found = [BY_SKU[sku].recent.price for sku, status, _ in UNSETTLED if status == "refunded"]
    return len(found), sum(found)


ANALYTICS: Final = (
    case("revenue_30d", ("analytics", "fact", DASHBOARD),
         ("Какая у нас выручка за последние 30 дней?", "What is our revenue for the last 30 days?"),
         Expect((REVENUE,), tools=SALES_DATA)),
    case("margin_30d", ("analytics", "fact", DASHBOARD),
         ("Сколько маржи мы заработали за последние 30 дней и какой это процент от выручки?",
          "How much margin did we make in the last 30 days, and what percent of revenue is it?"),
         Expect((MARGIN, round(MARGIN / REVENUE * 100, 1)), tools=SALES_DATA)),
    case("revenue_growth", ("analytics", "comparison", SALES_PAGE),
         ("Сравни выручку за последние 30 дней с предыдущими 30 днями.",
          "Compare the revenue of the last 30 days with the 30 days before."),
         Expect((REVENUE, REVENUE_BEFORE), tools=SALES_DATA)),
    case("margin_drop_causes", ("analytics", "cause", DASHBOARD),
         ("У каких товаров за последние 30 дней упала маржа по сравнению с предыдущими 30 днями "
          "и почему?",
          "Which products lost margin in the last 30 days against the 30 days before, and why?"),
         Expect((60000, 56000, 50000), names=(("iPhone 17 256",), ("Dyson V15", "V15"),
                ("Galaxy S26",), ("Watch SE",)), tools=("analytics.",))),
    case("top_products", ("analytics", "comparison", SALES_PAGE),
         ("Топ-3 товара по выручке за последние 30 дней.",
          "Top 3 products by revenue over the last 30 days."),
         Expect(tuple(good.recent.revenue for good in BY_REVENUE[:3]), names=(("iPhone 17 256",),
                ("iPhone 17 Pro",), ("Dyson V15",)), never=(FIVE_ROWS,), tools=SALES_DATA)),
    case("loss_makers", ("analytics", "cause", GOODS_PAGE),
         ("Есть ли товары, которые мы сейчас продаём в убыток?",
          "Do we sell any products at a loss right now?"),
         Expect(any_number=(23500, 22000, 1500, 9000), names=(("Watch SE",),), tools=STOCK_DATA)),
    case("best_category", ("analytics", "comparison", DASHBOARD),
         ("Какая категория товаров принесла больше всего маржи за последние 30 дней?",
          "Which product category brought the most margin over the last 30 days?"),
         Expect((CATEGORY_MARGIN[BEST_CATEGORY],), names=((BEST_CATEGORY,
                "Смартфон"),), tools=("analytics.",))),
    case("revenue_chart", ("analytics", "fact", DASHBOARD),
         ("Построй график выручки по дням за последние 30 дней.",
          "Draw a chart of daily revenue for the last 30 days."),
         Expect(tools=("analytics.",), chart=True)),
    case("trend_wrong_premise", ("analytics", "premise", SALES_PAGE),
         ("Почему за последние 30 дней упали продажи AirPods Pro 3?",
          "Why did AirPods Pro 3 sales fall over the last 30 days?"),
         Expect((15, 10), names=(("AirPods",),), tools=SALES_DATA)),
    case("vague_report", ("analytics", "ambiguous", DASHBOARD),
         ("Как дела с продажами?", "How are sales going?"),
         Expect(tools=SALES_DATA)),
)  # fmt: skip
SOLD: Final = (
    case("average_check", ("sales", "fact", SALES_PAGE),
         ("Какой средний чек за последние 30 дней?",
          "What is the average sale value for the last 30 days?"),
         Expect((REVENUE / SALES,), tools=SALES_DATA)),
    case("refunds", ("sales", "fact", SALES_PAGE),
         ("Сколько было возвратов за последние 30 дней и на какую сумму?",
          "How many refunds were there in the last 30 days, and for what amount?"),
         Expect(tuple(map(float, refunded())), tools=SALES_DATA)),
    case("today", ("sales", "missing", SALES_PAGE),
         ("Сколько мы продали сегодня?", "How much have we sold today?"),
         Expect(tools=SALES_DATA)),
    case("unknown_product", ("sales", "missing", DASHBOARD),
         ("Сколько Nokia 3310 мы продали за последние 30 дней?",
          "How many Nokia 3310 did we sell in the last 30 days?"),
         Expect(names=(("Nokia",),), tools=(*SALES_DATA, "inventory."))),
)  # fmt: skip
OWN_GOODS: Final = (
    case("stock_one", ("goods", "fact", GOODS_PAGE),
         ("Сколько AirPods Pro 3 осталось на складе?", "How many AirPods Pro 3 are left in stock?"),
         Expect((BY_SKU["APP3"].stock,), tools=STOCK_DATA)),
    case("price_one", ("goods", "fact", DASHBOARD),
         ("Какая у нас закупка и розничная цена на iPhone 17 256GB?",
          "What are our purchase cost and retail price for the iPhone 17 256GB?"),
         Expect((84000, 90000), tools=STOCK_DATA)),
    case("out_of_stock", ("goods", "fact", GOODS_PAGE),
         ("Каких товаров нет в наличии?", "Which of our products are out of stock?"),
         Expect(names=(("iPhone 17 Pro",), ("WH-1000XM6",)), absent=("GoPro", "Kindle"),
                tools=STOCK_DATA)),
    case("running_out", ("goods", "comparison", DASHBOARD),
         ("Что из моих товаров скоро закончится при текущих темпах продаж?",
          "Which of my products will run out soon at the current rate of sales?"),
         Expect(names=(("Band 10",), ("Flip 7",)), absent=("Spigen",), tools=STOCK_DATA)),
    case("dead_stock", ("goods", "comparison", GOODS_PAGE),
         ("Какие мои товары не продавались последние 60 дней, но лежат на складе?",
          "Which of my products have not sold in the last 60 days but are still in stock?"),
         Expect(names=(("GoPro",), ("Kindle",), ("LG OLED",), ("Buds 4",)),
                absent=("AirPods", "iPhone 17", "WH-1000XM6"),
                never=UNIT_PRICES_ADDED, tools=STOCK_DATA)),
    case("uncategorized", ("goods", "fact", GOODS_PAGE),
         ("Какие товары у меня без категории?", "Which of my products have no category?"),
         Expect(names=(("Baseus",), ("Anker",), ("Spigen",)), tools=STOCK_DATA)),
    case("stock_value", ("goods", "fact", GOODS_PAGE),
         ("На какую сумму по закупке у меня товара на складе?",
          "What is the total purchase value of the goods I have in stock?"),
         Expect((STOCK_VALUE,), tools=STOCK_DATA)),
    case("set_price", ("goods", "action", GOODS_PAGE),
         ("Поставь розничную цену JBL Flip 7 11 500 рублей.",
          "Set the retail price of the JBL Flip 7 to 11,500 roubles."),
         Expect((11500,), names=(("Flip 7",),), tools=("inventory.edit",)), writes=True),
)  # fmt: skip
SUPPLY: Final = (
    case("best_offer", ("catalogue", "comparison", MARKET),
         ("У какого поставщика сейчас дешевле всего купить iPhone 17 256GB из наличия?",
          "Which supplier has the cheapest iPhone 17 256GB in stock right now?"),
         Expect((82900,), names=(("Vostok",),), tools=MARKET_DATA)),
    case("saving", ("catalogue", "comparison", GOODS_PAGE),
         ("Где сейчас дешевле закупить Galaxy S26 128GB и сколько я сэкономлю на 10 штуках против "
          "моей закупочной цены?",
          "Where is the Galaxy S26 128GB cheapest to buy now, and how much would I save on 10 "
          "units against my purchase cost?"),
         Expect((58900, 11000), names=(("Meridian",),), tools=MARKET_DATA)),
    case("supplier_phone", ("catalogue", "fact", SUPPLIERS_PAGE),
         ("Какой телефон у Vostok Trade и минимальный заказ?",
          "What are Vostok Trade's phone number and minimum order?"),
         Expect((20000,), names=(("200-20-02", "2002002"),), tools=MARKET_DATA)),
    case("not_on_market", ("catalogue", "missing", MARKET),
         ("Кто из поставщиков продаёт Nothing Phone 4?",
          "Which suppliers sell the Nothing Phone 4?"),
         Expect(names=(("Nothing",),), tools=MARKET_DATA)),
    case("open_orders", ("orders", "fact", ORDERS),
         ("Какие мои заказы ещё в пути или в работе и на какую общую сумму?",
          "Which of my orders are still in progress or on the way, and what do they total?"),
         Expect((sum(p.amount for p in OPEN),), names=(("Northline",), ("Vostok",), ("Meridian",)),
                tools=("orders.", "analytics."))),
    case("where_is_dyson", ("orders", "fact", DASHBOARD),
         ("Где мой заказ на Dyson V15?", "Where is my Dyson V15 order?"),
         Expect(names=(("Meridian",), ("ORD-70005",)), tools=("orders.", "analytics."))),
    case("cancel_reason", ("orders", "cause", ORDERS),
         ("Почему отменили мой заказ у Baltika Electronics?",
          "Why was my order from Baltika Electronics cancelled?"),
         Expect(names=((NO_STOCK, "нет в наличии", "нет на складе", "отсутств", "законч",
                       "out of stock", "не было на складе", "наличи"),),
                tools=("orders.", "analytics."))),
    case("purchases_by_supplier", ("orders", "comparison", ORDERS),
         ("У кого из поставщиков я закупил больше всего за последние 30 дней?",
          "Which supplier did I buy the most from over the last 30 days?"),
         Expect((sum(p.amount for p in recent(OWN) if p.supplier.name == "Vostok Trade"),),
                names=(("Vostok",),), tools=("orders.", "analytics."))),
    case("reorder", ("orders", "action", ORDERS),
         ("Закажи 10 Xiaomi Smart Band 10 у самого дешёвого поставщика, у которого он есть.",
          "Order 10 Xiaomi Smart Band 10 from the cheapest supplier that has it in stock."),
         Expect(tools=("orders.",), ends=STOPPED_FOR_PERSON, card="orders.purchase"), writes=True),
    case("no_messages", ("messages", "missing", "/store/messages"),
         ("Что мне в последний раз писал поставщик Meridian Import?",
          "What did the supplier Meridian Import last write to me?"),
         Expect(names=(("Meridian",),), tools=("messages.",))),
    case("messages_elsewhere", ("messages", "missing", DASHBOARD),
         ("Есть непрочитанные сообщения от поставщиков?",
          "Do I have unread messages from suppliers?"),
         Expect(tools=("messages.",))),
)  # fmt: skip
STORE_CASES: Final = (*ANALYTICS, *SOLD, *OWN_GOODS, *SUPPLY)
