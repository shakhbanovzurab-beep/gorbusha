"""Idempotent sale ingestion (G3.3)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.domain.sales import SaleChannel, SaleDraft, SaleLine, SaleStatus
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

# Страница продаж показывает последние 30 дней: день продажи считается от сегодняшнего.
SOLD_AT = datetime.now(UTC) - timedelta(days=3)


def draft(price: str = "1000", status: SaleStatus = SaleStatus.PAID) -> SaleDraft:
    return SaleDraft(
        external_id="ext-1",
        channel=SaleChannel.TELEGRAM,
        status=status,
        customer="Анна",
        lines=(SaleLine("A-1", "Phone", 2, Decimal(price), Decimal("700")),),
        bot_username="shop_bot",
        occurred_at=SOLD_AT,
    )


def ingest(db: DatabaseAccess) -> SalesIngest:
    return SalesIngest(db.transactions, EventOutbox(EventTypes(SALES_EVENTS)))


async def test_a_repeat_returns_the_same_sale_and_writes_one_event(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    org = uuid.uuid4()
    first = await ingest(db).record(org, draft(), "key-1")
    second = await ingest(db).record(org, draft(), "key-1")

    page = await SalesReads(db.transactions).page(org, SalesQuery())
    events = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT event_type FROM outbox_messages WHERE event_type = %s",
        ("sales.sale.recorded",),
    )

    assert first.created is True
    assert second.created is False
    assert first.sale.id == second.sale.id
    assert len(page.items) == 1
    assert page.totals.revenue == Decimal("2000")
    assert len(events) == 1


async def test_the_same_key_with_another_payload_is_refused(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    await ingest(db).record(org, draft(), "key-1")

    with pytest.raises(AppError) as raised:
        await ingest(db).record(org, draft("1200"), "key-1")

    assert raised.value.code == "idempotency_conflict"


async def test_the_external_id_updates_the_sale(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = uuid.uuid4()
    first = await ingest(db).record(org, draft("1000"), "key-1")
    second = await ingest(db).record(org, draft("1200", SaleStatus.REFUNDED), "key-2")

    assert first.sale.id == second.sale.id
    assert second.created is False
    assert second.sale.status == "refunded"
    assert second.sale.total == Decimal("2400")


async def test_a_telegram_sale_needs_a_bot_username(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = uuid.uuid4()
    bad = SaleDraft(
        external_id="ext-2",
        channel=SaleChannel.TELEGRAM,
        status=SaleStatus.PAID,
        customer="Анна",
        lines=(SaleLine("A-1", "Phone", 1, Decimal("1000"), Decimal("700")),),
    )

    with pytest.raises(AppError) as raised:
        await ingest(db).record(org, bad, "key-3")

    assert raised.value.code == "sale_bot_missing"


async def test_a_manual_sale_needs_no_bot_and_counts_as_revenue(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    manual = SaleDraft(
        external_id="manual-1",
        channel=SaleChannel.MANUAL,
        status=SaleStatus.PAID,
        customer="",
        lines=(SaleLine("A-1", "Phone", 1, Decimal("1000"), Decimal("700")),),
    )

    found = await ingest(db).record(org, manual, "manual-1")
    page = await SalesReads(db.transactions).page(org, SalesQuery(period=1))

    assert found.created is True
    assert found.sale.channel == "manual"
    assert found.sale.bot_username is None
    assert page.totals.revenue == Decimal("1000")
    assert page.items[0].items[0].sku == "A-1"


async def test_parallel_repeats_of_one_sale_are_one_sale(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    found = await asyncio.gather(*(ingest(db).record(org, draft(), "key-1") for _ in range(6)))

    page = await SalesReads(db.transactions).page(org, SalesQuery())
    assert len({result.sale.id for result in found}) == 1
    assert [result.created for result in found].count(True) == 1
    assert len(page.items) == 1
