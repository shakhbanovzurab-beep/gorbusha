"""Leo reads sale ids and changes one or many statuses through the gateway's card."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

import pytest
from prometheus_client import CollectorRegistry
from pydantic import ValidationError

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.agent_tools.previews import render_preview
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.application.reads import SalesQuery, SalesReads
from gorbusha.features.sales.channels.agent_specs import (
    ChangeSaleStatus,
    SalesArgs,
    SalesOutput,
    SaleStatusOut,
)
from gorbusha.features.sales.channels.agent_tools import sales_tools
from gorbusha.features.sales.channels.agent_words import SALE_STATUS
from gorbusha.features.sales.contracts.events import SALES_EVENTS
from gorbusha.features.sales.domain.sales import SaleChannel, SaleDraft, SaleLine, SaleStatus
from tests.features.sales.sale_ports import no_origins
from tests.harness.database_access import DatabaseAccess


def draft(external_id: str, status: SaleStatus) -> SaleDraft:
    return SaleDraft(
        external_id=external_id,
        channel=SaleChannel.MANUAL,
        status=status,
        customer="",
        lines=(SaleLine("A-1", "Phone", 1, Decimal("1000"), Decimal("700")),),
        occurred_at=datetime.now(UTC),
    )


def context(org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(uuid.uuid4(), org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30)
    )


def tools(
    db: DatabaseAccess,
) -> tuple[ReadTool[SalesArgs, SalesOutput], WriteTool[ChangeSaleStatus, SaleStatusOut]]:
    outbox = EventOutbox(EventTypes([*SALES_EVENTS, ActionItemExecuted]))
    manage = SalesManage(db.transactions, outbox, no_origins())
    items = ActionItems(EffectLedger(EffectKeyMetrics(CollectorRegistry())), outbox)
    bound = {tool.spec.name: tool for tool in sales_tools(db.transactions, manage, items)}
    report, status = bound["sales.report"], bound["sales.change_status"]
    assert isinstance(report, ReadTool)
    assert isinstance(status, WriteTool)
    return (
        cast(ReadTool[SalesArgs, SalesOutput], report),
        cast(WriteTool[ChangeSaleStatus, SaleStatusOut], status),
    )


async def seed(db: DatabaseAccess) -> uuid.UUID:
    org = uuid.uuid4()
    ingest = SalesIngest(db.transactions, EventOutbox(EventTypes(SALES_EVENTS)))
    await ingest.record(org, draft("paid-1", SaleStatus.PAID), "paid-1")
    await ingest.record(org, draft("pending-1", SaleStatus.PENDING), "pending-1")
    await ingest.record(org, draft("paid-2", SaleStatus.PAID), "paid-2")
    return org


async def test_the_report_returns_sale_ids_status_filter_and_cursor(db: DatabaseAccess) -> None:
    org = await seed(db)
    report, _status = tools(db)

    all_sales = await report.run(SalesArgs(days=30, limit=2), context(org))
    pending = await report.run(SalesArgs(days=30, status="pending"), context(org))

    assert all_sales.output is not None
    assert len(all_sales.output.sales) == 2
    assert all_sales.output.next_cursor is not None
    assert all(isinstance(sale.id, uuid.UUID) for sale in all_sales.output.sales)
    assert pending.output is not None
    assert [sale.status for sale in pending.output.sales] == ["pending"]
    assert pending.output.next_cursor is None


async def test_a_status_change_plans_renders_and_runs_once_per_key(db: DatabaseAccess) -> None:
    org = await seed(db)
    _report, status = tools(db)
    ctx = context(org)
    planned = await status.plan(ChangeSaleStatus(from_status="pending", status="paid"), ctx)
    assert isinstance(planned, PlannedEffect)

    preview = await status.preview(planned, ctx)
    card = render_preview(SALE_STATUS, preview, "ru")
    result = await status.execute(planned, ctx, "key-1")
    again = await status.execute(planned, ctx, "key-1")
    page = await SalesReads(db.transactions).page(org, SalesQuery())
    noop = await status.plan(ChangeSaleStatus(all=True, status="paid"), ctx)
    assert isinstance(noop, PlannedEffect)
    unchanged = await status.execute(noop, ctx, "key-2")

    assert preview.key == "agent.sales.status"
    assert card.title == "Изменить статус продажи"
    assert dict(card.fields)["Статус"] == "Оплачена"
    assert dict(card.fields)["Продаж"] == "1"
    assert result.output is not None
    assert (result.output.updated, result.output.changed) == (1, True)
    assert again.output is not None
    assert again.output.model_dump() == result.output.model_dump()
    assert (page.totals.paid_count, page.totals.pending_count) == (3, 0)
    assert unchanged.output is not None
    assert (unchanged.output.updated, unchanged.output.unchanged) == (0, 3)
    assert unchanged.output.changed is False


async def test_refund_needs_a_reason_and_missing_targets_are_not_found(
    db: DatabaseAccess,
) -> None:
    org = await seed(db)
    _report, status = tools(db)
    ctx = context(org)

    no_reason = await status.plan(ChangeSaleStatus(all=True, status="refunded", reason="  "), ctx)
    missing = await status.plan(ChangeSaleStatus(sale_ids=[uuid.uuid4()], status="paid"), ctx)
    refunded = await status.plan(
        ChangeSaleStatus(
            sale_ids=[
                sale.id
                for sale in (await SalesReads(db.transactions).page(org, SalesQuery())).items[:1]
            ],
            status="refunded",
            reason="Покупатель вернул товар",
        ),
        ctx,
    )

    assert isinstance(no_reason, ToolError)
    assert (no_reason.code, no_reason.params) == (
        ToolErrorCode.INVALID_ARGUMENTS,
        {"fields": "reason"},
    )
    assert isinstance(missing, ToolError)
    assert missing.code is ToolErrorCode.NOT_FOUND
    assert isinstance(refunded, PlannedEffect)
    result = await status.execute(refunded, ctx, "refund-key")
    assert result.output is not None
    assert (result.output.status, result.output.updated) == ("refunded", 1)


def test_the_status_change_accepts_exactly_one_selector() -> None:
    with pytest.raises(ValidationError):
        ChangeSaleStatus(status="paid")
    with pytest.raises(ValidationError):
        ChangeSaleStatus(sale_ids=[uuid.uuid4()], all=True, status="paid")
