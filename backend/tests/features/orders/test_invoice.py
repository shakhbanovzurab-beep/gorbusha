"""The supplier order invoice carries both parties, lines, totals and the order comment."""

from decimal import Decimal

from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.application.invoice import order_invoice_document
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_an_order_invoice_uses_the_order_and_store_contacts(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    supplier, product = offers[0]
    draft = await drafts.create(store, user)
    added = await drafts.add_items(store, draft.id, [AddLine(supplier, product, 1)])
    [order] = await sender.send(store, user, added.id)

    document = order_invoice_document(order)

    assert document.number == order.number
    assert document.seller.name == "Поставщик А"
    assert document.buyer.name == "Магазин"
    assert any("Хамза" in line for line in document.buyer.details)
    assert any("Москва, ТЦ Пример" in line for line in document.buyer.details)
    assert any("@hamza_store" in line for line in document.buyer.details)
    assert [(line.name, line.quantity, line.total) for line in document.lines] == [
        ("Phone", 1, Decimal("1200"))
    ]
    assert document.total == Decimal("1200")
    assert ("Статус", "Отправлен поставщику") in document.meta
    assert ("Доставка", "Курьер") in document.meta
    assert document.signatures == (
        ("Отпустил", "Поставщик А"),
        ("Получил", "Магазин"),
    )
