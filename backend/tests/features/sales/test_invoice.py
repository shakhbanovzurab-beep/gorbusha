"""The store sale invoice carries the store's card and the buyer's contacts."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.invoice import sale_invoice_document
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.domain.sales import SaleChannel, SaleDraft, SaleLine, SaleStatus
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed_sale(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, str]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"store-{org.hex[:8]}",
                name="ТехноМир",
                legal_name="ООО Техномир",
                kind="store",
                created_by=user,
                address="Москва, ТЦ Пример, павильон 7",
                contact_name="Хамза",
                phone="+7 999 999-99-99",
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title="head",
            )
        )
        session.add(
            StoreProfile(
                org_id=org,
                profile="Электроника и аксессуары",
                telegram_username="technomir",
            )
        )
    outbox = EventOutbox(EventTypes(SALES_EVENTS))
    draft = SaleDraft(
        external_id="sale-1",
        channel=SaleChannel.MANUAL,
        status=SaleStatus.PAID,
        customer="Анна",
        customer_phone="+7 999 111-22-33",
        customer_username="anna_buyer",
        customer_address="Казань, Баумана 5",
        lines=(SaleLine("A-1", "Phone", 2, Decimal("1000"), Decimal("700")),),
        occurred_at=datetime(2026, 12, 17, 9, tzinfo=UTC),
        manager="Менеджер Ольга",
    )
    found = await SalesIngest(db.transactions, outbox).record(org, draft, "sale-1")
    return org, found.sale.id, found.sale.number


async def test_a_sale_invoice_has_the_store_card_and_buyer_contacts(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, sale_id, number = await seed_sale(db)
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])

    document = await sale_invoice_document(db.transactions, ports, org, sale_id)

    assert document.number == number
    assert document.seller.name == "ТехноМир"
    assert any("ООО Техномир" in line for line in document.seller.details)
    assert any("Москва, ТЦ Пример" in line for line in document.seller.details)
    assert any("@technomir" in line for line in document.seller.details)
    assert document.buyer.name == "Анна"
    assert any("+7 999 111-22-33" in line for line in document.buyer.details)
    assert any("@anna_buyer" in line for line in document.buyer.details)
    assert any("Казань, Баумана 5" in line for line in document.buyer.details)
    assert [(line.name, line.quantity, line.total) for line in document.lines] == [
        ("Phone", 2, Decimal("2000"))
    ]
    assert document.total == Decimal("2000")
    assert ("Статус", "Оплачена") in document.meta
    assert ("Канал", "Вручную") in document.meta
    assert ("Менеджер", "Менеджер Ольга") in document.meta


async def test_another_store_cannot_read_the_invoice(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    _org, sale_id, _number = await seed_sale(db)
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])

    with pytest.raises(AppError) as refused:
        await sale_invoice_document(db.transactions, ports, uuid.uuid4(), sale_id)

    assert refused.value.code == "sale_not_found"
