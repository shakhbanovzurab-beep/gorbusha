"""The account's mailbox: read its address and retry provisioning (G8.11)."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.provisioning import MailboxFacts, MailboxProvisioner
from gorbusha.features.mail.channels.http.access import MailAccess, require_mail
from gorbusha.features.mail.contracts import MailboxRequest


class MailboxOut(BaseModel):
    """The account's mailbox; the password is never part of this contract."""

    address: str
    status: str
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int
    last_error: str | None


def mailbox_out(facts: MailboxFacts) -> MailboxOut:
    return MailboxOut(
        address=facts.address,
        status=facts.status,
        imap_host=facts.imap_host,
        imap_port=facts.imap_port,
        smtp_host=facts.smtp_host,
        smtp_port=facts.smtp_port,
        last_error=facts.last_error,
    )


def build_mailbox_router(
    mailboxes: MailboxProvisioner,
    transactions: HomeTransactions,
    ports: PortDirectory,
) -> APIRouter:
    """The account's mailbox routes."""
    router = APIRouter(prefix="/v1/mail", tags=["mail"])
    access = require_mail(transactions, ports)

    @router.get("/mailbox")
    async def read_mailbox(who: Annotated[MailAccess, Depends(access)]) -> MailboxOut:
        """The account's mailbox address and transport status."""
        facts = await mailboxes.facts(who.home, who.account_id)
        if facts is None:
            raise AppError("mailbox_not_found", HTTPStatus.NOT_FOUND)
        return mailbox_out(facts)

    @router.post("/mailbox", status_code=HTTPStatus.CREATED)
    async def ensure_mailbox(who: Annotated[MailAccess, Depends(access)]) -> MailboxOut:
        """Create the account's mailbox if it was made before mail existed."""
        found = await mailboxes.facts(who.home, who.account_id)
        if found is not None and found.status != "failed":
            return mailbox_out(found)
        await mailboxes.provision(
            MailboxRequest(who.home, who.account_id, who.user_id, who.slug, who.name, who.kind)
        )
        facts = await mailboxes.facts(who.home, who.account_id)
        if facts is None:
            raise AppError("mailbox_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        return mailbox_out(facts)

    @router.post("/mailbox/retry", status_code=HTTPStatus.ACCEPTED)
    async def retry_mailbox(who: Annotated[MailAccess, Depends(access)]) -> MailboxOut:
        """Ask the provider again after a failed provisioning."""
        await mailboxes.retry(who.home, who.account_id, who.user_id)
        facts = await mailboxes.facts(who.home, who.account_id)
        if facts is None:
            raise AppError("mailbox_not_found", HTTPStatus.NOT_FOUND)
        return mailbox_out(facts)

    return router
