"""The supplier's price lists and their parse runs (`/v1/catalog/price-lists*`, G1.2)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.catalog.application.price_list_reads import (
    ImportFacts,
    PriceListFacts,
    PriceListReads,
)
from gorbusha.features.catalog.application.price_list_reads import (
    PriceListDetail as PriceListDetailFacts,
)
from gorbusha.features.catalog.application.price_lists import PriceListDraft, PriceLists
from gorbusha.features.catalog.channels.http.access import AccountAccess, PricesDependency
from gorbusha.features.catalog.domain.imports import PriceListKind, PriceListStatus


class ImportOut(BaseModel):
    """One parse run."""

    status: str
    stats: dict[str, object]
    errors: list[dict[str, object]]
    started_at: datetime
    finished_at: datetime | None


class PriceListOut(BaseModel):
    """A price list as the supplier's screen lists it."""

    id: UUID
    vendor_id: UUID
    vendor_name: str
    kind: str
    file_name: str
    file_size: int
    comment: str
    status: str
    items_count: int
    error_code: str | None
    uploaded_at: datetime
    processed_at: datetime | None


class PriceListList(BaseModel):
    """The account's price lists."""

    items: list[PriceListOut]


class PriceListDetailOut(BaseModel):
    """A price list and its recent runs."""

    price_list: PriceListOut
    imports: list[ImportOut]


class PriceListIn(BaseModel):
    """A new price list: the vendor, the kind, the claimed upload and a comment."""

    model_config = ConfigDict(extra="forbid")

    vendor_id: UUID
    kind: PriceListKind
    upload_id: UUID
    comment: Annotated[str, Field(max_length=2000)] = ""


class ReplaceIn(BaseModel):
    """The replacement upload."""

    model_config = ConfigDict(extra="forbid")

    upload_id: UUID


class VendorChangeIn(BaseModel):
    """Move a price list to another supplier."""

    model_config = ConfigDict(extra="forbid")

    vendor_id: UUID


def import_out(facts: ImportFacts) -> ImportOut:
    return ImportOut(
        status=facts.status,
        stats=facts.stats,
        errors=facts.errors,
        started_at=facts.started_at,
        finished_at=facts.finished_at,
    )


def price_list_out(facts: PriceListFacts) -> PriceListOut:
    return PriceListOut(
        id=facts.id,
        vendor_id=facts.vendor_id,
        vendor_name=facts.vendor_name,
        kind=facts.kind,
        file_name=facts.file_name,
        file_size=facts.file_size,
        comment=facts.comment,
        status=facts.status,
        items_count=facts.items_count,
        error_code=facts.error_code,
        uploaded_at=facts.uploaded_at,
        processed_at=facts.processed_at,
    )


def detail_out(facts: PriceListDetailFacts) -> PriceListDetailOut:
    return PriceListDetailOut(
        price_list=price_list_out(facts.price_list),
        imports=[import_out(item) for item in facts.imports],
    )


def price_list_read_routes(
    router: APIRouter, reads: PriceListReads, dependency: PricesDependency
) -> None:
    """Add the routes that read price lists."""

    @router.get("/price-lists")
    async def list_price_lists(
        access: Annotated[AccountAccess, Depends(dependency)],
        kind: PriceListKind | None = None,
        vendor_id: UUID | None = None,
        status: PriceListStatus | None = None,
    ) -> PriceListList:
        """The account's price lists, newest first."""
        found = await reads.list(
            access.account_id,
            kind=None if kind is None else kind.value,
            vendor_id=vendor_id,
            status=None if status is None else status.value,
        )
        return PriceListList(items=[price_list_out(item) for item in found])

    @router.get("/price-lists/{price_list_id}")
    async def read_price_list(
        price_list_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> PriceListDetailOut:
        """The list, its counts and its five latest runs."""
        return detail_out(await reads.detail(access.account_id, price_list_id))


def price_list_write_routes(
    router: APIRouter, price_lists: PriceLists, dependency: PricesDependency
) -> None:
    """Add the routes that upload, replace, refresh and remove price lists."""

    @router.post("/price-lists", status_code=HTTPStatus.ACCEPTED)
    async def create_price_list(
        body: PriceListIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> PriceListOut:
        """Claim the upload and queue its parse."""
        facts = await price_lists.create(
            access.account_id,
            access.user_id,
            PriceListDraft(body.vendor_id, body.kind, body.upload_id, body.comment),
        )
        return price_list_out(facts)

    @router.put("/price-lists/{price_list_id}/file", status_code=HTTPStatus.ACCEPTED)
    async def replace_price_list(
        price_list_id: UUID,
        body: ReplaceIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> PriceListOut:
        """Replace the file; the new parse keeps the old offers until it succeeds."""
        facts = await price_lists.replace(
            access.account_id,
            access.user_id,
            price_list_id,
            body.upload_id,
        )
        return price_list_out(facts)

    @router.patch("/price-lists/{price_list_id}/vendor")
    async def reassign_price_list(
        price_list_id: UUID,
        body: VendorChangeIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> PriceListOut:
        """Move the list and its offers to another supplier."""
        facts = await price_lists.reassign(
            access.account_id,
            access.user_id,
            price_list_id,
            body.vendor_id,
        )
        return price_list_out(facts)

    @router.post("/price-lists/{price_list_id}/refresh", status_code=HTTPStatus.ACCEPTED)
    async def refresh_price_list(
        price_list_id: UUID,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> PriceListOut:
        """Parse the stored file again without uploading it."""
        facts = await price_lists.refresh(access.account_id, access.user_id, price_list_id)
        return price_list_out(facts)

    @router.delete("/price-lists/{price_list_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_price_list(
        price_list_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Remove the list and the offers it brought."""
        await price_lists.delete(access.account_id, price_list_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)
