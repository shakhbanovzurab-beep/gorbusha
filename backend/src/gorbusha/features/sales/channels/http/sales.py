"""The store's sales read API (`/v1/sales`, G3.2)."""

import asyncio
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.pdf.invoice_pdf import build_invoice_pdf
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.pdf import pdf_response
from gorbusha.features.sales.application.ingest import SalesIngest
from gorbusha.features.sales.application.invoice import sale_invoice_document
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.application.reads import (
    SaleFacts,
    SalePageFacts,
    SalesQuery,
    SalesReads,
    SaleTotals,
)
from gorbusha.features.sales.channels.http.access import SalesAccess, require_store
from gorbusha.features.sales.channels.http.invoice_link import add_invoice_link_route
from gorbusha.features.sales.channels.http.sale_bulk import add_bulk_routes
from gorbusha.features.sales.domain.sales import SaleChannel, SaleDraft, SaleLine, SaleStatus


class SaleItemOut(BaseModel):
    sku: str
    name: str
    quantity: int
    price: Decimal
    cost: Decimal


class SaleOut(BaseModel):
    id: UUID
    number: str
    external_id: str | None
    channel: str
    status: str
    status_reason: str | None
    customer: str
    customer_phone: str | None
    customer_username: str | None
    customer_address: str | None
    bot_username: str | None
    manager: str | None
    total: Decimal
    cost: Decimal
    margin: Decimal
    occurred_at: datetime
    items: list[SaleItemOut]


class SaleTotalsOut(BaseModel):
    paid_count: int
    revenue: Decimal
    average: Decimal
    margin: Decimal
    pending_count: int
    refunded_count: int
    telegram_count: int
    telegram_revenue: Decimal
    telegram_share: float


class SalePageOut(BaseModel):
    items: list[SaleOut]
    next_cursor: str | None
    totals: SaleTotalsOut


class ManualSaleLineIn(BaseModel):
    """One manually entered line of an offline sale."""

    model_config = ConfigDict(extra="forbid")

    sku: str = Field(default="", max_length=120)
    name: str = Field(min_length=1, max_length=300)
    quantity: int = Field(ge=1, le=9999)
    price: Decimal = Field(ge=0)
    cost: Decimal = Field(ge=0)


class ManualSaleIn(BaseModel):
    """An offline sale the store records by hand."""

    model_config = ConfigDict(extra="forbid")

    customer: str = Field(default="", max_length=200)
    occurred_at: datetime | None = None
    items: list[ManualSaleLineIn] = Field(min_length=1, max_length=100)


class SaleStatusIn(BaseModel):
    """A new status of a sale; a refund carries its reason."""

    model_config = ConfigDict(extra="forbid")

    status: SaleStatus
    reason: str = Field(default="", max_length=300)


class SalesQueryIn(BaseModel):
    """The filters of the sales table."""

    period: Annotated[int, Field(ge=0, le=3650)] = 30
    channel: Annotated[str | None, Field(max_length=16)] = None
    q: Annotated[str | None, Field(max_length=200)] = None
    limit: Annotated[int, Field(ge=1, le=200)] = 100
    cursor: Annotated[str | None, Field(max_length=256)] = None


def sale_out(facts: SaleFacts) -> SaleOut:
    return SaleOut(
        id=facts.id,
        number=facts.number,
        external_id=facts.external_id,
        channel=facts.channel,
        status=facts.status,
        status_reason=facts.status_reason,
        customer=facts.customer,
        customer_phone=facts.customer_phone,
        customer_username=facts.customer_username,
        customer_address=facts.customer_address,
        bot_username=facts.bot_username,
        manager=facts.manager,
        total=facts.total,
        cost=facts.cost,
        margin=facts.margin,
        occurred_at=facts.occurred_at,
        items=[
            SaleItemOut(
                sku=item.sku,
                name=item.name,
                quantity=item.quantity,
                price=item.price,
                cost=item.cost,
            )
            for item in facts.items
        ],
    )


def totals_out(facts: SaleTotals) -> SaleTotalsOut:
    return SaleTotalsOut(
        paid_count=facts.paid_count,
        revenue=facts.revenue,
        average=facts.average,
        margin=facts.margin,
        pending_count=facts.pending_count,
        refunded_count=facts.refunded_count,
        telegram_count=facts.telegram_count,
        telegram_revenue=facts.telegram_revenue,
        telegram_share=facts.telegram_share,
    )


def page_out(facts: SalePageFacts) -> SalePageOut:
    return SalePageOut(
        items=[sale_out(item) for item in facts.items],
        next_cursor=facts.next_cursor,
        totals=totals_out(facts.totals),
    )


def build_sales_router(
    reads: SalesReads,
    ingest: SalesIngest,
    manage: SalesManage,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """One store's sales with filters, keyset paging and totals."""
    router = APIRouter(prefix="/v1/sales", tags=["sales"])
    dependency = require_store(transactions, ports)
    add_bulk_routes(router, manage, dependency)
    add_invoice_link_route(router, transactions, ports, dependency)

    @router.post("/manual", status_code=201)
    async def record_manual_sale(
        body: ManualSaleIn,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleOut:
        """Record an offline sale as a paid manual sale."""
        external_id = f"manual-{new_id()}"
        draft = SaleDraft(
            external_id=external_id,
            channel=SaleChannel.MANUAL,
            status=SaleStatus.PAID,
            customer=body.customer,
            lines=tuple(
                SaleLine(item.sku, item.name, item.quantity, item.price, item.cost)
                for item in body.items
            ),
            occurred_at=body.occurred_at,
        )
        found = await ingest.record(access.account_id, draft, external_id)
        return sale_out(found.sale)

    @router.patch("/{sale_id}/status")
    async def change_sale_status(
        sale_id: UUID,
        body: SaleStatusIn,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleOut:
        """Change a sale's status; a refund needs its reason."""
        facts = await manage.change_status(access.account_id, sale_id, body.status, body.reason)
        return sale_out(facts)

    @router.delete("/{sale_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_sale(
        sale_id: UUID,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> None:
        """Delete a sale recorded by mistake and its lines."""
        await manage.delete(access.account_id, sale_id)

    @router.get("/{sale_id}/invoice")
    async def sale_invoice(
        sale_id: UUID,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> Response:
        """Render the sale invoice as an inline PDF for a new browser tab."""
        document = await sale_invoice_document(transactions, ports, access.account_id, sale_id)
        data = await asyncio.to_thread(build_invoice_pdf, document)
        return pdf_response(data, f"Накладная {document.number}.pdf")

    @router.get("")
    async def list_sales(
        access: Annotated[SalesAccess, Depends(dependency)],
        query: Annotated[SalesQueryIn, Query()],
    ) -> SalePageOut:
        """Sales of the store, newest first; only paid sales count in revenue."""
        return page_out(
            await reads.page(
                access.account_id,
                SalesQuery(
                    period=query.period,
                    channel=query.channel,
                    query=query.q,
                    limit=query.limit,
                    cursor=query.cursor,
                ),
            )
        )

    return router
