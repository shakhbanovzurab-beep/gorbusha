"""The store's server-built PDF catalogue: `POST /v1/store/export/pdf` (ADR 0086)."""

import asyncio
from decimal import Decimal
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.pdf_export import (
    DEFAULT_FIELDS,
    PdfField,
    PdfRow,
    build_catalog_pdf,
)
from gorbusha.features.inventory.channels.http.access import StoreAccess, require_store


class PdfRowIn(BaseModel):
    """One visible market row as the store export dialog sees it."""

    model_config = ConfigDict(extra="forbid")

    sku: Annotated[str, Field(max_length=120)] = ""
    name: Annotated[str, Field(min_length=1, max_length=300)]
    brand: Annotated[str, Field(max_length=120)] = ""
    category: Annotated[str, Field(max_length=120)] = ""
    supplier: Annotated[str, Field(max_length=120)] = ""
    country: Annotated[str, Field(max_length=120)] = ""
    purchase: Annotated[Decimal, Field(ge=0)]
    markup: Annotated[Decimal, Field(ge=0)]
    sale: Annotated[Decimal, Field(ge=0)]
    stock: Annotated[int | None, Field(ge=-999999, le=999999)] = None


class PdfExportIn(BaseModel):
    """The rows and the title of one catalogue export."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=1, max_length=120)] = "Каталог с наценкой"
    fields: Annotated[list[PdfField], Field(min_length=1, max_length=10)] = Field(
        default_factory=lambda: list(DEFAULT_FIELDS)
    )
    rows: Annotated[list[PdfRowIn], Field(min_length=1, max_length=20000)]


def build_pdf_router(transactions: Transactions, ports: PortDirectory) -> APIRouter:
    """The PDF is rendered here, with the font in the image, and never in the browser."""
    router = APIRouter(prefix="/v1/store", tags=["inventory"])
    dependency = require_store(transactions, ports)

    @router.post("/export/pdf")
    async def export_pdf(
        body: PdfExportIn, access: Annotated[StoreAccess, Depends(dependency)]
    ) -> Response:
        """Build the catalogue with the bundled DejaVu font and return the file."""
        del access
        rows = [
            PdfRow(
                sku=row.sku,
                name=row.name,
                brand=row.brand,
                category=row.category,
                supplier=row.supplier,
                country=row.country.strip().upper(),
                purchase=row.purchase,
                markup=row.markup,
                sale=row.sale,
                stock=row.stock,
            )
            for row in body.rows
        ]
        data = await asyncio.to_thread(build_catalog_pdf, body.title, rows, body.fields)
        filename = quote(f"{body.title}.pdf")
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )

    return router
