"""Sale status changes and deletion of a mistaken record (2026-12-08)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.domain.sales import SaleChannel, SaleDraft, SaleLine, SaleStatus
from tests.features.sales.sale_ports import no_origins
from tests.harness.connections import fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

# Список показывает продажи последних 30 дней: дата отсчитывается от дня прогона.
SOLD_AT = datetime.now(UTC) - timedelta(days=1)


def draft(external_id: str = "manual-test") -> SaleDraft:
    return SaleDraft(
        external_id=external_id,
        channel=SaleChannel.MANUAL,
        status=SaleStatus.PAID,
        customer="",
        lines=(SaleLine("A-1", "Phone", 1, Decimal("1000"), Decimal("700")),),
        occurred_at=SOLD_AT,
    )


def services(db: DatabaseAccess) -> tuple[SalesIngest, SalesManage]:
    outbox = EventOutbox(EventTypes(SALES_EVENTS))
    return (
        SalesIngest(db.transactions, outbox),
        SalesManage(db.transactions, outbox, no_origins()),
    )


async def test_a_refund_needs_its_reason_and_leaves_revenue(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    ingest, manage = services(db)
    found = await ingest.record(org, draft(), "manual-test")

    with pytest.raises(AppError) as raised:
        await manage.change_status(org, found.sale.id, SaleStatus.REFUNDED, "  ")
    assert raised.value.code == "sale_reason_required"

    updated = await manage.change_status(
        org, found.sale.id, SaleStatus.REFUNDED, "Покупатель вернул товар"
    )
    page = await SalesReads(db.transactions).page(org, SalesQuery())

    assert updated.status == "refunded"
    assert updated.status_reason == "Покупатель вернул товар"
    assert page.totals.revenue == Decimal("0")
    assert page.totals.refunded_count == 1


async def test_a_paid_status_clears_the_refund_reason(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    ingest, manage = services(db)
    found = await ingest.record(org, draft(), "manual-test")
    await manage.change_status(org, found.sale.id, SaleStatus.REFUNDED, "Брак")

    updated = await manage.change_status(org, found.sale.id, SaleStatus.PAID, "ошибся статусом")

    assert updated.status == "paid"
    assert updated.status_reason is None


async def test_deleting_a_sale_removes_its_lines_and_emits_an_event(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    org = uuid.uuid4()
    ingest, manage = services(db)
    found = await ingest.record(org, draft(), "manual-test")

    await manage.delete(org, found.sale.id)

    page = await SalesReads(db.transactions).page(org, SalesQuery())
    lines = await fetch_value(
        run_slot.claimed.connection,
        "SELECT count(*) FROM sale_items WHERE sale_id = %s",
        (str(found.sale.id),),
    )
    events = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("sales.sale.deleted",),
    )

    assert page.items == ()
    assert page.totals.revenue == Decimal("0")
    assert lines == 0
    assert len(events) == 1


async def test_bulk_status_and_delete_change_only_the_found_sales(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    ingest, manage = services(db)
    first = await ingest.record(org, draft("manual-first"), "manual-first")
    second = await ingest.record(org, draft("manual-second"), "manual-second")

    updated = await manage.change_status_many(
        org, (first.sale.id, second.sale.id), SaleStatus.REFUNDED, "Брак"
    )
    page = await SalesReads(db.transactions).page(org, SalesQuery())
    deleted = await manage.delete_many(org, (first.sale.id, uuid.uuid4()))
    left = await SalesReads(db.transactions).page(org, SalesQuery())

    assert updated == 2
    assert page.totals.refunded_count == 2
    assert deleted == 1
    assert [item.id for item in left.items] == [second.sale.id]


async def test_another_store_cannot_change_a_foreign_sale(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    ingest, manage = services(db)
    found = await ingest.record(org, draft(), "manual-test")

    with pytest.raises(AppError) as raised:
        await manage.change_status(
            uuid.uuid4(), found.sale.id, SaleStatus.REFUNDED, "Чужой возврат"
        )

    assert raised.value.code == "sale_not_found"
