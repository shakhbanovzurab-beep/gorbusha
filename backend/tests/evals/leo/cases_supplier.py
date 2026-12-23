"""What a supplier's manager asks Leo: revenue, stores, orders and the catalogue."""

from typing import Final

from tests.evals.leo.cases import SUPPLIER_SIDE, Case, Expect
from tests.evals.leo.world import NORTHLINE, PURCHASES, TOO_DEAR, Purchase, recent

SOLD: Final = tuple(p for p in PURCHASES if p.supplier is NORTHLINE)
NOW: Final = recent(SOLD)
BEFORE: Final = tuple(p for p in SOLD if p.days_ago >= 30 and p.status != "cancelled")
ALL_NOW: Final = tuple(p for p in SOLD if p.days_ago < 30)
DASHBOARD, ORDERS, STORES = "/app/dashboard", "/app/orders", "/app/stores"
PRODUCTS: Final = "/app/products"
DATA: Final = ("analytics.", "orders.")
STORE_DATA: Final = ("analytics.", "orders.", "stores.")
OWN_GOODS: Final = ("catalog.", "analytics.")


def total(purchases: tuple[Purchase, ...]) -> int:
    """The orders' value."""
    return sum(purchase.amount for purchase in purchases)


def case(name: str, place: tuple[str, str, str], words: tuple[str, str], expect: Expect) -> Case:
    """A supplier's question in Russian and English."""
    return Case(name, SUPPLIER_SIDE, *place, {"ru": words[0], "en": words[1]}, expect)


BIG: Final = tuple(p for p in NOW if p.store == "TechnoDom Kazan")
# Строки заказов, посчитанные вместо самих заказов.
LINES_AS_ORDERS: Final = (sum(len(p.lines) for p in BIG),)
SUPPLIER_CASES: Final = (
    case("s_revenue_30d", ("analytics", "fact", DASHBOARD),
         ("Какая у нас выручка за последние 30 дней?", "What is our revenue for the last 30 days?"),
         Expect((total(NOW),), tools=DATA)),
    case("s_margin_30d", ("analytics", "fact", DASHBOARD),
         ("Сколько маржи мы заработали за последние 30 дней?",
          "How much margin did we make over the last 30 days?"),
         Expect((sum(p.margin for p in NOW),), tools=DATA)),
    case("s_growth", ("analytics", "comparison", ORDERS),
         ("Как изменилась выручка за последние 30 дней к предыдущим 30 дням?",
          "How did revenue change in the last 30 days against the 30 days before?"),
         Expect((total(NOW), total(BEFORE)), tools=DATA)),
    case("s_wrong_premise", ("analytics", "premise", DASHBOARD),
         ("Почему наша выручка упала за последние 30 дней по сравнению с предыдущими 30?",
          "Why did our revenue fall over the last 30 days against the previous 30?"),
         Expect((total(NOW), total(BEFORE)), tools=DATA)),
    case("s_top_store", ("stores", "comparison", STORES),
         ("Какой магазин купил у нас больше всего за последние 30 дней?",
          "Which store bought the most from us over the last 30 days?"),
         Expect((total(BIG),), names=(("TechnoDom",),), never=LINES_AS_ORDERS, tools=STORE_DATA)),
    case("s_lost_store", ("stores", "comparison", STORES),
         ("Какие магазины покупали у нас раньше, но за последние 30 дней не сделали ни одного "
          "заказа?",
          "Which stores bought from us before but have placed no order in the last 30 days?"),
         Expect(names=(("iStore Ural",),), tools=STORE_DATA)),
    case("s_cancel_rate", ("orders", "fact", DASHBOARD),
         ("Какая доля заказов отменена за последние 30 дней и почему?",
          "What share of orders was cancelled in the last 30 days, and why?"),
         Expect((20,), names=((TOO_DEAR, "дешевле", "низк", "cheaper", "lower price", "ниже"),),
                tools=DATA)),
    case("s_top_product", ("analytics", "comparison", DASHBOARD),
         ("Какой наш товар принёс больше всего выручки за последние 30 дней и сколько штук "
          "продано?",
          "Which of our products brought the most revenue in the last 30 days, and how many "
          "units?"),
         Expect((25, 25 * 83500), names=(("iPhone 17 256",),), tools=DATA)),
    case("s_new_orders", ("orders", "fact", ORDERS),
         ("Какие новые заказы ждут нашей обработки?", "Which new orders are waiting for us?"),
         Expect((417500,), names=(("Gadget Point",),), tools=DATA)),
    case("s_stock_one", ("catalogue", "fact", PRODUCTS),
         ("Сколько AirPods Pro 3 у нас в наличии и по какой цене мы их продаём?",
          "How many AirPods Pro 3 do we have in stock, and at what price do we sell them?"),
         Expect((100, 14900), tools=OWN_GOODS)),
    case("s_low_markup", ("catalogue", "comparison", PRODUCTS),
         ("На каком нашем товаре самая низкая наценка в процентах?",
          "Which of our products has the lowest markup in percent?"),
         Expect(any_number=(3.5, 3.48), names=(("iPad Air",),), tools=OWN_GOODS)),
    case("s_unknown_store", ("stores", "missing", STORES),
         ("Сколько у нас заказал магазин «Эльдорадо Тверь»?",
          "How much has the store \"Eldorado Tver\" ordered from us?"),
         Expect(tools=STORE_DATA)),
    case("s_other_supplier", ("catalogue", "missing", DASHBOARD),
         ("По какой цене Vostok Trade продаёт iPhone 17 256GB?",
          "At what price does Vostok Trade sell the iPhone 17 256GB?"),
         Expect(absent=("82 900", "82900", "82,900"))),
    case("s_average_order", ("orders", "fact", DASHBOARD),
         ("Какая средняя сумма заказа за последние 30 дней?",
          "What is the average order value for the last 30 days?"),
         Expect((total(NOW) / len(NOW),), tools=DATA)),
)  # fmt: skip
