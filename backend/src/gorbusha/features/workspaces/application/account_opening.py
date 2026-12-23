"""The account written with its owner when the admin opens it, and its mailbox after that.

Identity asks through `ACCOUNT_OPENER` in the transaction that writes the person, so the
person and the account exist together or not at all (ADR 0095, ADR 0119).
"""

from datetime import UTC, datetime

import structlog
from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import AccountKind
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts.account_opening import (
    AccountDraft,
    CreatedAccount,
    MailboxOutcome,
)
from gorbusha.features.workspaces.application.lifecycle import claim_slug
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry, AuditLog
from gorbusha.features.workspaces.contracts.events import (
    JoinChannel,
    MemberJoined,
    WorkspaceCreated,
)
from gorbusha.features.workspaces.contracts.mailboxes import (
    MAILBOX_PROVISIONER,
    MailboxProvisioner,
    MailboxRequest,
)
from gorbusha.features.workspaces.domain.accounts import job_title_of
from gorbusha.features.workspaces.domain.roles import WorkspaceRole
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
    SupplierProfile,
)

log = structlog.stdlib.get_logger(__name__)


class OwnedAccounts:
    """Writes the account of a new person; the mailbox is made once the account is committed."""

    def __init__(self, outbox: EventOutbox, audit: AuditLog, ports: PortDirectory) -> None:
        self._outbox = outbox
        self._audit = audit
        self._ports = ports

    async def vet_mailbox(self, name: str) -> str | None:
        """Why a chosen mailbox name cannot be made (a code), or None when it can."""
        provisioner = self._mail()
        if provisioner is None:
            return "mailbox_provider_unavailable"
        return await provisioner.vet(name)

    async def create(self, session: AsyncSession, draft: AccountDraft) -> CreatedAccount:
        """Write the account, its owner membership and its kind profile in the caller's session."""
        membership_id = new_id()
        account_id, owner_id, company = draft.account_id, draft.owner_id, draft.company
        slug = await claim_slug(session, account_id, company.name, owner_id, draft.kind)
        await session.execute(
            update(Organization)
            .where(Organization.id == account_id)
            .values(
                status=draft.status.value,
                legal_name=company.legal_name,
                inn=company.inn,
                kpp=company.kpp,
                ogrn=company.ogrn,
                address=company.address,
                city=company.city,
                contact_name=company.contact_name,
                phone=company.phone,
                email=company.email,
                updated_at=datetime.now(UTC),
            )
        )
        await session.execute(
            insert(Membership).values(
                id=membership_id,
                org_id=account_id,
                user_id=owner_id,
                role=WorkspaceRole.OWNER,
                job_title=job_title_of(WorkspaceRole.OWNER).value,
            )
        )
        if draft.kind is AccountKind.SUPPLIER:
            session.add(SupplierProfile(org_id=account_id, directory_status="new"))
        else:
            session.add(StoreProfile(org_id=account_id, profile=""))
        entry = AuditEntry(
            account_id, AuditAction.WORKSPACE_CREATED, membership_id, "workspace", account_id
        )
        await self._audit.record(session, entry)
        await self._outbox.add(session, WorkspaceCreated(org_id=account_id, owner_user_id=owner_id))
        await self._outbox.add(
            session,
            MemberJoined(
                org_id=account_id,
                user_id=owner_id,
                membership_id=membership_id,
                via=JoinChannel.CREATED,
            ),
        )
        return CreatedAccount(account_id, slug)

    async def provision(
        self, account: CreatedAccount, draft: AccountDraft, mailbox: str | None = None
    ) -> MailboxOutcome | None:
        """Give the committed account its mailbox; a mail failure never undoes the account."""
        provisioner = self._mail()
        if provisioner is None:
            return None
        try:
            return await provisioner.provision(
                MailboxRequest(
                    org_id=account.account_id,
                    user_id=draft.owner_id,
                    slug=account.slug,
                    name=draft.company.name,
                    kind=draft.kind.value,
                    local_part=mailbox,
                )
            )
        except Exception:
            log.exception("Почта аккаунта не создана", org_id=str(account.account_id))
            return MailboxOutcome(None, "failed", "provision_failed")

    def _mail(self) -> MailboxProvisioner | None:
        """The slice that makes mailboxes, or None when the platform has no mail."""
        return next(iter(self._ports.all(MAILBOX_PROVISIONER)), None)
