"""`POST /v1/sales/{sale_id}/invoice/link`: the sale invoice as a three-day shareable link."""

import asyncio
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.pdf.invoice_pdf import build_invoice_pdf
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.invoices.contracts import INVOICE_LINKS, InvoiceSubject, SharedInvoice
from gorbusha.features.sales.application.invoice import sale_invoice_document
from gorbusha.features.sales.channels.http.access import SalesAccess, SalesDependency


class InvoiceLinkOut(BaseModel):
    """A link anyone may open until `expires_at`, and its clck.ru short form if asked and given."""

    url: str
    expires_at: datetime
    short_url: str | None = None


ShortQuery = Annotated[
    bool, Query(description="Also return a clck.ru short form of the link, for sharing.")
]


def add_invoice_link_route(
    router: APIRouter, transactions: Transactions, ports: PortDirectory, dependency: SalesDependency
) -> None:
    """Render the invoice once and publish the snapshot behind a fresh link."""

    @router.post("/{sale_id}/invoice/link", status_code=201)
    async def sale_invoice_link(
        sale_id: UUID,
        access: Annotated[SalesAccess, Depends(dependency)],
        *,
        short: ShortQuery = False,
    ) -> InvoiceLinkOut:
        """Publish the sale invoice PDF behind a link that lives three days."""
        document = await sale_invoice_document(transactions, ports, access.account_id, sale_id)
        data = await asyncio.to_thread(build_invoice_pdf, document)
        published = await ports.get(INVOICE_LINKS).publish(
            SharedInvoice(
                org_id=access.account_id,
                user_id=access.user_id,
                subject=InvoiceSubject.SALE,
                subject_id=sale_id,
                filename=f"Накладная {document.number}.pdf",
                pdf=data,
            ),
            shorten=short,
        )
        return InvoiceLinkOut(
            url=published.url, expires_at=published.expires_at, short_url=published.short_url
        )
