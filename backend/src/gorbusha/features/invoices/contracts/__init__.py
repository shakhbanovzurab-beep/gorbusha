"""What other slices use of invoices: publish a rendered invoice PDF as a three-day link."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.invoices.domain.links import InvoiceSubject

__all__ = ["INVOICE_LINKS", "InvoiceLinks", "InvoiceSubject", "PublishedInvoice", "SharedInvoice"]


@dataclass(frozen=True, slots=True)
class SharedInvoice:
    """One invoice to publish: whose it is, what it documents and its rendered bytes."""

    org_id: UUID
    user_id: UUID
    subject: InvoiceSubject
    subject_id: UUID
    filename: str
    pdf: bytes


@dataclass(frozen=True, slots=True)
class PublishedInvoice:
    """The link anyone may open until it expires."""

    url: str
    expires_at: datetime


class InvoiceLinks(Protocol):
    """Stores a snapshot of an invoice and answers its public link."""

    async def publish(self, invoice: SharedInvoice) -> PublishedInvoice:
        """Keep the PDF for three days behind a fresh unguessable link."""
        ...


INVOICE_LINKS: PortKey[InvoiceLinks] = PortKey("invoices.links")
