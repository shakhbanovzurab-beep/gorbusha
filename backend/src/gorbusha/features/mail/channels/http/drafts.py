"""Drafts, their files and sending (ADR 0100)."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.drafts import DraftInput
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels.http.access import MailAccess, require_mail
from gorbusha.features.mail.channels.http.draft_schemas import (
    MailAttachBody,
    MailDraftBody,
    MailDraftFileOut,
    MailDraftOut,
    MailDraftSaveBody,
    MailSentOut,
    draft_out,
    file_out,
)
from gorbusha.features.mail.channels.http.schemas import MailLinkOut


def _content(body: MailDraftBody) -> DraftInput:
    return DraftInput(
        body.mode,
        body.source_message_id,
        tuple(body.to),
        tuple(body.cc),
        tuple(body.bcc),
        body.subject,
        body.html,
        body.text,
    )


def build_drafts_router(
    mail: MailServices, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """The person's drafts in the account."""
    router = APIRouter(prefix="/v1/mail/drafts", tags=["mail"])
    access = require_mail(transactions, ports)

    @router.get("")
    async def list_drafts(who: Annotated[MailAccess, Depends(access)]) -> list[MailDraftOut]:
        """The person's drafts, newest first."""
        return [draft_out(item) for item in await mail.drafts.listed(who.account_id, who.user_id)]

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_draft(
        who: Annotated[MailAccess, Depends(access)], body: MailDraftBody
    ) -> MailDraftOut:
        """A new draft; a forward brings the original's files."""
        return draft_out(await mail.drafts.create(who.account_id, who.user_id, _content(body)))

    @router.get("/{draft_id}")
    async def read_draft(
        who: Annotated[MailAccess, Depends(access)], draft_id: UUID
    ) -> MailDraftOut:
        """A draft with its files."""
        return draft_out(await mail.drafts.get(who.account_id, who.user_id, draft_id))

    @router.put("/{draft_id}")
    async def save_draft(
        who: Annotated[MailAccess, Depends(access)], draft_id: UUID, body: MailDraftSaveBody
    ) -> MailDraftOut:
        """Save a draft made from `version`; an older version is refused with 409."""
        facts = await mail.drafts.save(
            who.account_id, who.user_id, draft_id, _content(body), body.version
        )
        return draft_out(facts)

    @router.delete("/{draft_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_draft(who: Annotated[MailAccess, Depends(access)], draft_id: UUID) -> None:
        """Discard a draft and its files."""
        await mail.drafts.delete(who.account_id, who.user_id, draft_id)

    @router.post("/{draft_id}/files", status_code=HTTPStatus.CREATED)
    async def attach_file(
        who: Annotated[MailAccess, Depends(access)], draft_id: UUID, body: MailAttachBody
    ) -> MailDraftFileOut:
        """Attach a ready `mail_attachment` upload."""
        item = await mail.drafts.attach(
            who.account_id, who.user_id, draft_id, body.upload_id, inline=body.inline
        )
        return file_out(item)

    @router.delete("/{draft_id}/files/{file_id}", status_code=HTTPStatus.NO_CONTENT)
    async def detach_file(
        who: Annotated[MailAccess, Depends(access)], draft_id: UUID, file_id: UUID
    ) -> None:
        """Remove a file from a draft."""
        await mail.drafts.detach(who.account_id, who.user_id, draft_id, file_id)

    @router.get("/{draft_id}/files/{file_id}")
    async def file_link(
        who: Annotated[MailAccess, Depends(access)], draft_id: UUID, file_id: UUID
    ) -> MailLinkOut:
        """A short-lived link to show a draft's file."""
        url = await mail.drafts.file_link(who.account_id, who.user_id, draft_id, file_id)
        return MailLinkOut(url=url, filename="", content_type="")

    @router.post("/{draft_id}/send")
    async def send_draft(
        who: Annotated[MailAccess, Depends(access)], draft_id: UUID
    ) -> MailSentOut:
        """Send the draft over SMTP; the draft is gone once the server took the message."""
        sent = await mail.sending.send_draft(who.account_id, who.user_id, draft_id, who.name)
        await mail.topics.publish(who.account_id, {"type": "mail.sent"})
        return MailSentOut(status="sent", message_id=sent.message_id)

    return router
