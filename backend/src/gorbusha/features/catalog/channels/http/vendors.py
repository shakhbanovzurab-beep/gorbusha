"""The supplier's upstream vendors (`/v1/catalog/vendors*`, G1.2)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.catalog.application.vendor_reads import VendorFacts, VendorReads
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.channels.http.access import AccountAccess, PricesDependency


class VendorOut(BaseModel):
    """An upstream vendor with what it brought to the catalogue."""

    id: UUID
    name: str
    price_lists: int
    offers: int
    last_uploaded_at: datetime | None


class VendorIn(BaseModel):
    """A new vendor's name."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]


class VendorRenameIn(BaseModel):
    """The new name of an existing vendor."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]


class VendorList(BaseModel):
    """The account's vendors."""

    items: list[VendorOut]


def vendor_out(facts: VendorFacts) -> VendorOut:
    return VendorOut(
        id=facts.id,
        name=facts.name,
        price_lists=facts.price_lists,
        offers=facts.offers,
        last_uploaded_at=facts.last_uploaded_at,
    )


def vendor_routes(
    router: APIRouter, reads: VendorReads, vendors: Vendors, dependency: PricesDependency
) -> None:
    """Add the vendor routes to the catalogue's router."""

    @router.get("/vendors")
    async def list_vendors(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> VendorList:
        """The account's upstream vendors, by name."""
        found = await reads.list(access.account_id)
        return VendorList(items=[vendor_out(item) for item in found])

    @router.post("/vendors", status_code=HTTPStatus.CREATED)
    async def create_vendor(
        body: VendorIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> VendorOut:
        """Create a vendor unique by normalized name inside the account."""
        return vendor_out(await vendors.create(access.account_id, body.name))

    @router.patch("/vendors/{vendor_id}")
    async def rename_vendor(
        vendor_id: UUID,
        body: VendorRenameIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> VendorOut:
        """Rename a vendor; its price lists and offers stay."""
        return vendor_out(await vendors.rename(access.account_id, vendor_id, body.name))

    @router.delete("/vendors/{vendor_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_vendor(
        vendor_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Remove a vendor with its price lists; products shared with others stay."""
        await vendors.delete(access.account_id, vendor_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)
