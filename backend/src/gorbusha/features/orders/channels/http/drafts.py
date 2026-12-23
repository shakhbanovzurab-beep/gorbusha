"""A store's draft routes (`/v1/drafts`, G2.2)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import AddLine, DraftPatch, Drafts
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.channels.http.access import (
    AccountDependency,
    OrderAccess,
    require_store,
)
from gorbusha.features.orders.channels.http.draft_schemas import (
    DraftBulkAdjustIn,
    DraftBulkQuantityIn,
    DraftIn,
    DraftItemIdsIn,
    DraftItemsIn,
    DraftList,
    DraftOut,
    QuantityIn,
    draft_out,
)
from gorbusha.features.orders.channels.http.order_out import OrderList, order_out


def build_drafts_router(
    drafts: Drafts,
    sender: DraftSender,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """The store's open draft and its lines."""
    router = APIRouter(prefix="/v1/drafts", tags=["orders"])
    dependency = require_store(transactions, ports)
    _draft_routes(router, drafts, dependency)
    _item_routes(router, drafts, dependency)

    @router.post("/{draft_id}/send")
    async def send_draft(
        draft_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> OrderList:
        """Split the draft into one order per supplier; a repeat returns the same orders."""
        found = await sender.send(access.account_id, access.user_id, draft_id)
        return OrderList(items=[order_out(item) for item in found])

    return router


def _draft_routes(router: APIRouter, drafts: Drafts, dependency: AccountDependency) -> None:
    @router.get("")
    async def list_drafts(
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftList:
        """The store's open draft, if one exists."""
        found = await drafts.list(access.account_id)
        return DraftList(items=[draft_out(item) for item in found])

    @router.post("")
    async def create_draft(
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Return the open draft, creating it once."""
        return draft_out(await drafts.create(access.account_id, access.user_id))

    @router.get("/{draft_id}")
    async def read_draft(
        draft_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> DraftOut:
        """One draft of this store."""
        return draft_out(await drafts.get(access.account_id, draft_id))

    @router.patch("/{draft_id}")
    async def change_draft(
        draft_id: UUID,
        body: DraftIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Change delivery, payment or the comment."""
        return draft_out(
            await drafts.patch(
                access.account_id,
                draft_id,
                DraftPatch(body.delivery, body.payment, body.comment),
            )
        )

    @router.delete("/{draft_id}", status_code=204)
    async def delete_draft(
        draft_id: UUID, access: Annotated[OrderAccess, Depends(dependency)]
    ) -> Response:
        """Delete the open draft."""
        await drafts.delete(access.account_id, draft_id)
        return Response(status_code=204)


def _item_routes(router: APIRouter, drafts: Drafts, dependency: AccountDependency) -> None:
    @router.post("/{draft_id}/items")
    async def add_items(
        draft_id: UUID,
        body: DraftItemsIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Add market products; the same supplier, product and country merges."""
        return draft_out(
            await drafts.add_items(
                access.account_id,
                draft_id,
                [
                    AddLine(item.supplier_id, item.product_id, item.quantity, item.country)
                    for item in body.items
                ],
            )
        )

    @router.post("/{draft_id}/items/bulk/quantity")
    async def change_items_quantity(
        draft_id: UUID,
        body: DraftBulkQuantityIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Set the same quantity on several lines; unknown ids are ignored."""
        return draft_out(
            await drafts.set_items_quantity(access.account_id, draft_id, body.ids, body.quantity)
        )

    @router.post("/{draft_id}/items/bulk/adjust")
    async def adjust_items_quantity(
        draft_id: UUID,
        body: DraftBulkAdjustIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Change several lines' quantities by the same delta."""
        return draft_out(
            await drafts.adjust_items_quantity(access.account_id, draft_id, body.ids, body.delta)
        )

    @router.post("/{draft_id}/items/bulk/delete")
    async def remove_items(
        draft_id: UUID,
        body: DraftItemIdsIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Remove several lines at once; ids that are already gone are ignored."""
        return draft_out(await drafts.remove_items(access.account_id, draft_id, body.ids))

    @router.patch("/{draft_id}/items/{item_id}")
    async def change_quantity(
        draft_id: UUID,
        item_id: UUID,
        body: QuantityIn,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Change one line's quantity."""
        return draft_out(
            await drafts.set_quantity(access.account_id, draft_id, item_id, body.quantity)
        )

    @router.delete("/{draft_id}/items/{item_id}")
    async def remove_item(
        draft_id: UUID,
        item_id: UUID,
        access: Annotated[OrderAccess, Depends(dependency)],
    ) -> DraftOut:
        """Remove one line."""
        return draft_out(await drafts.remove_item(access.account_id, draft_id, item_id))
