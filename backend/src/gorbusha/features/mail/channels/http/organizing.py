"""Labels and folders of the account's mail (ADR 0100)."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.organizing import FolderChange, FolderWanted
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels.http.access import MailAccess, require_mail
from gorbusha.features.mail.channels.http.schemas import (
    MailFolderBody,
    MailFolderEditBody,
    MailFolderOut,
    MailLabelBody,
    MailLabelEditBody,
    MailLabelOut,
    folder_out,
    label_out,
)


def build_organizing_router(
    mail: MailServices, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """Create, rename and delete labels and folders."""
    router = APIRouter(prefix="/v1/mail", tags=["mail"])
    access = require_mail(transactions, ports)

    @router.post("/labels", status_code=HTTPStatus.CREATED)
    async def create_label(
        who: Annotated[MailAccess, Depends(access)], body: MailLabelBody
    ) -> MailLabelOut:
        """A new label."""
        return label_out(await mail.organizing.create_label(who.account_id, body.name, body.color))

    @router.patch("/labels/{label_id}", status_code=HTTPStatus.NO_CONTENT)
    async def change_label(
        who: Annotated[MailAccess, Depends(access)], label_id: UUID, body: MailLabelEditBody
    ) -> None:
        """Rename a label or change its colour."""
        await mail.organizing.change_label(who.account_id, label_id, body.name, body.color)

    @router.delete("/labels/{label_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_label(who: Annotated[MailAccess, Depends(access)], label_id: UUID) -> None:
        """Delete a label; its messages stay."""
        await mail.organizing.delete_label(who.account_id, label_id)

    @router.post("/folders", status_code=HTTPStatus.CREATED)
    async def create_folder(
        who: Annotated[MailAccess, Depends(access)], body: MailFolderBody
    ) -> MailFolderOut:
        """A new folder on the mail server, at the top or inside one of the person's folders."""
        wanted = FolderWanted(body.name, body.icon, body.color, body.parent_id)
        return folder_out(await mail.organizing.create_folder(who.account_id, wanted))

    @router.patch("/folders/{folder_id}", status_code=HTTPStatus.NO_CONTENT)
    async def change_folder(
        who: Annotated[MailAccess, Depends(access)], folder_id: UUID, body: MailFolderEditBody
    ) -> None:
        """Rename or move a folder of the person's own, or change its icon or colour."""
        moving = "parent_id" in body.model_fields_set
        change = FolderChange(body.name, body.icon, body.color, moving, body.parent_id)
        await mail.organizing.change_folder(who.account_id, folder_id, change)

    @router.delete("/folders/{folder_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_folder(who: Annotated[MailAccess, Depends(access)], folder_id: UUID) -> None:
        """Delete a folder of the person's own with its messages."""
        await mail.organizing.delete_folder(who.account_id, folder_id)

    return router
