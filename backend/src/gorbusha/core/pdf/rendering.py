"""The branded invoice PDF for a request: drawn in a worker thread.

fpdf2 with fontTools takes about 20 MB of code, and every process of the backend imports the
slices that offer invoices. The library is therefore loaded by the first invoice, in its thread.
"""

import asyncio

from gorbusha.core.pdf.invoice import InvoiceDocument


async def render_invoice(document: InvoiceDocument) -> bytes:
    """The finished PDF; drawing is processor work and never runs on the event loop."""
    return await asyncio.to_thread(_drawn, document)


def _drawn(document: InvoiceDocument) -> bytes:
    from gorbusha.core.pdf.invoice_pdf import (  # noqa: PLC0415 — fpdf2 грузится с первой накладной
        build_invoice_pdf,
    )

    return build_invoice_pdf(document)
