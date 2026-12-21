"""`POST /v1/orders/{order_id}/invoice/link`: the order invoice as a three-day shareable link."""

import asyncio
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from gorbusha.core.pdf.invoice_pdf import build_invoice_pdf
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.invoices.contracts import INVOICE_LINKS, InvoiceSubject, SharedInvoice
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.invoice import order_invoice_document
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.channels.http.access import AccountDependency, OrderAccess


class InvoiceLinkOut(BaseModel):
    """A link anyone may open until `expires_at`, and its clck.ru short form if asked and given."""

    url: str
    expires_at: datetime
    short_url: str | None = None


ShortQuery = Annotated[
    bool, Query(description="Also return a clck.ru short form of the link, for sharing.")
]


def add_invoice_link_route(
    router: APIRouter, orders: OrdersView, dependency: AccountDependency, ports: PortDirectory
) -> None:
    """Render the invoice once and publish the snapshot behind a fresh link."""

    @router.post("/{order_id}/invoice/link", status_code=201)
    async def order_invoice_link(
        order_id: UUID,
        access: Annotated[OrderAccess, Depends(dependency)],
        *,
        short: ShortQuery = False,
    ) -> InvoiceLinkOut:
        """Publish the order invoice PDF behind a link that lives three days."""
        actor = ActorContext(access.account_id, access.user_id, access.kind)
        facts = await orders.get(actor, order_id)
        data = await asyncio.to_thread(build_invoice_pdf, order_invoice_document(facts))
        published = await ports.get(INVOICE_LINKS).publish(
            SharedInvoice(
                org_id=access.account_id,
                user_id=access.user_id,
                subject=InvoiceSubject.ORDER,
                subject_id=order_id,
                filename=f"Накладная {facts.number}.pdf",
                pdf=data,
            ),
            shorten=short,
        )
        return InvoiceLinkOut(
            url=published.url, expires_at=published.expires_at, short_url=published.short_url
        )
