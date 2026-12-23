"""Order facts as a branded supplier invoice document."""

from gorbusha.core.pdf.invoice import InvoiceDocument, InvoiceLine, InvoiceParty
from gorbusha.features.orders.application.facts import OrderFacts

STATUS = {
    "sent": "Отправлен поставщику",
    "processing": "Подтверждён",
    "packed": "Собирается",
    "shipped": "В пути",
    "delivered": "Получен",
    "cancelled": "Отменён",
}
PAYMENT = {"pending": "Ожидает оплаты", "paid": "Оплачен"}
DELIVERY = {"pickup": "Самовывоз", "courier": "Курьер", "transport": "Транспортная компания"}


def order_invoice_document(facts: OrderFacts) -> InvoiceDocument:
    """What the supplier hands to the store: both cards, lines, totals and the order comment."""
    return InvoiceDocument(
        number=facts.number,
        issued_at=facts.created_at,
        seller=InvoiceParty(
            label="Поставщик",
            name=facts.supplier_name,
            details=_details(
                ("Контакт", facts.supplier_contact),
                ("Телефон", facts.supplier_phone),
                ("Город", facts.supplier_city),
            ),
        ),
        buyer=InvoiceParty(
            label="Магазин",
            name=facts.store_name,
            details=_details(
                ("Контакт", facts.store_contact),
                ("Телефон", facts.store_phone),
                ("Telegram", _telegram(facts.store_telegram)),
                ("Адрес", facts.store_address or facts.store_city),
            ),
        ),
        lines=tuple(
            InvoiceLine(
                sku=item.sku or "—",
                name=f"{item.name} ({item.country})" if item.country else item.name,
                quantity=item.quantity,
                price=item.price,
                total=item.price * item.quantity,
            )
            for item in facts.items
        ),
        total=facts.total,
        meta=(
            ("Статус", STATUS.get(facts.status, facts.status)),
            ("Оплата", PAYMENT.get(facts.payment, facts.payment)),
            ("Доставка", DELIVERY.get(facts.delivery, facts.delivery)),
        ),
        note=f"Комментарий к заказу: {facts.comment}" if facts.comment else "",
        signatures=(
            ("Отпустил", facts.supplier_name),
            ("Получил", facts.store_name),
        ),
    )


def _details(*entries: tuple[str, str]) -> tuple[str, ...]:
    return tuple(f"{label}: {value.strip()}" for label, value in entries if value.strip())


def _telegram(value: str) -> str:
    clean = value.strip().lstrip("@")
    return f"@{clean}" if clean else ""
