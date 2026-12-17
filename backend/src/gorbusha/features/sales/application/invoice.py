"""Sale facts and the store card as a branded sales invoice document."""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pdf.invoice import InvoiceDocument, InvoiceLine, InvoiceParty
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.application.reads import SaleFacts, sale_facts
from gorbusha.features.sales.infrastructure.records import Sale
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountFacts

STATUS = {"paid": "Оплачена", "pending": "Ожидает оплаты", "refunded": "Возврат"}
CHANNEL = {
    "telegram": "Telegram",
    "site": "Сайт",
    "retail": "Розница",
    "api": "API",
    "manual": "Вручную",
}


async def sale_invoice_document(
    transactions: Transactions,
    ports: PortDirectory,
    org_id: UUID,
    sale_id: UUID,
) -> InvoiceDocument:
    """Load one sale and the store's own card, then shape its invoice."""
    async with transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        row = await session.scalar(select(Sale).where(Sale.id == sale_id, Sale.org_id == org_id))
        if row is None:
            raise AppError("sale_not_found", HTTPStatus.NOT_FOUND)
        facts = await sale_facts(session, row)
        account = await ports.get(ACCOUNT_READER).account(session, org_id)
    return _document(facts, account)


def _document(facts: SaleFacts, account: AccountFacts | None) -> InvoiceDocument:
    seller_name = account.name if account is not None else "Магазин"
    buyer_name = facts.customer.strip() or "Покупатель"
    meta = [
        ("Статус", STATUS.get(facts.status, facts.status)),
        ("Канал", CHANNEL.get(facts.channel, facts.channel)),
    ]
    if facts.manager:
        meta.append(("Менеджер", facts.manager))
    return InvoiceDocument(
        number=facts.number,
        issued_at=facts.occurred_at,
        seller=InvoiceParty(
            label="Продавец",
            name=seller_name,
            details=_seller_details(account),
        ),
        buyer=InvoiceParty(
            label="Покупатель",
            name=buyer_name,
            details=_details(
                ("Телефон", facts.customer_phone or ""),
                ("Telegram", _telegram(facts.customer_username or "")),
                ("Адрес", facts.customer_address or ""),
            ),
        ),
        lines=tuple(
            InvoiceLine(
                sku=item.sku or "—",
                name=item.name,
                quantity=item.quantity,
                price=item.price,
                total=item.price * item.quantity,
            )
            for item in facts.items
        ),
        total=facts.total,
        meta=tuple(meta),
        note=(
            f"Причина возврата: {facts.status_reason}"
            if facts.status == "refunded" and facts.status_reason
            else ""
        ),
        signatures=(("Отпустил", seller_name), ("Получил", buyer_name)),
    )


def _seller_details(account: AccountFacts | None) -> tuple[str, ...]:
    if account is None:
        return ()
    telegram = account.store.telegram_username if account.store is not None else ""
    legal = account.legal_name if account.legal_name and account.legal_name != account.name else ""
    return _details(
        ("Юридическое лицо", legal),
        ("Адрес", account.address or account.city),
        ("Контакт", account.contact_name),
        ("Телефон", account.phone),
        ("Telegram", _telegram(telegram)),
    )


def _details(*entries: tuple[str, str]) -> tuple[str, ...]:
    return tuple(f"{label}: {value.strip()}" for label, value in entries if value.strip())


def _telegram(value: str) -> str:
    clean = value.strip().lstrip("@")
    return f"@{clean}" if clean else ""
