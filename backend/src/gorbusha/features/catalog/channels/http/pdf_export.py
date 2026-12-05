"""The supplier's server-built PDF catalogue: `POST /v1/catalog/export/pdf`."""

from decimal import Decimal
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.channels.http.access import AccountAccess, require_prices
from gorbusha.features.inventory.contracts.pdf import PdfField, PdfRow, build_catalog_pdf


class CatalogPdfRowIn(BaseModel):
    """One catalogue row as the supplier export dialog sees it."""

    model_config = ConfigDict(extra="forbid")

    sku: Annotated[str, Field(max_length=120)] = ""
    name: Annotated[str, Field(min_length=1, max_length=300)]
    brand: Annotated[str, Field(max_length=120)] = ""
    category: Annotated[str, Field(max_length=120)] = ""
    country: Annotated[str, Field(max_length=120)] = ""
    purchase: Annotated[Decimal, Field(ge=0)]
    offers_count: Annotated[int, Field(ge=0, le=100000)] = 0
    stock: Annotated[int | None, Field(ge=-999999, le=999999)] = None
    currency: Annotated[str, Field(max_length=12)] = "RUB"
    updated_at: Annotated[str, Field(max_length=40)] = ""


class CatalogPdfExportIn(BaseModel):
    """The rows, fields and title of one supplier catalogue export."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=1, max_length=120)] = "Каталог товаров"
    fields: Annotated[list[PdfField], Field(min_length=1, max_length=13)]
    rows: Annotated[list[CatalogPdfRowIn], Field(min_length=1, max_length=20000)]


def build_catalog_pdf_router(
    transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The PDF is rendered here, with the font in the image, and never in the browser."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)

    @router.post("/export/pdf")
    async def export_pdf(
        body: CatalogPdfExportIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Build the supplier catalogue with the bundled DejaVu font."""
        del access
        rows = [
            PdfRow(
                sku=row.sku,
                name=row.name,
                brand=row.brand,
                category=row.category,
                supplier="",
                country=row.country.strip().upper(),
                purchase=row.purchase,
                markup=Decimal(0),
                sale=Decimal(0),
                stock=row.stock,
                offers_count=row.offers_count,
                currency=row.currency,
                updated_at=row.updated_at,
            )
            for row in body.rows
        ]
        data = build_catalog_pdf(body.title, rows, body.fields)
        filename = quote(f"{body.title}.pdf")
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
        )

    return router
