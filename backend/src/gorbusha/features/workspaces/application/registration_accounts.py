"""Accounts born from a legal-entity registration: pending until their subscription is paid."""

from datetime import UTC, datetime
from uuid import UUID

import structlog
from sqlalchemy import insert, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.contracts import MAILBOX_PROVISIONER, MailboxRequest
from gorbusha.features.workspaces.application.lifecycle import claim_slug
from gorbusha.features.workspaces.contracts import (
    AccountKind,
    AuditAction,
    AuditEntry,
    AuditLog,
    CompanyDetails,
    CreatedAccount,
)
from gorbusha.features.workspaces.contracts.events import (
    JoinChannel,
    MemberJoined,
    WorkspaceCreated,
    WorkspaceResumed,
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


class RegistrationAccountsService:
    """Creates the pending account of a registration and activates it after payment."""

    def __init__(
        self,
        transactions: HomeTransactions,
        outbox: EventOutbox,
        audit: AuditLog,
        ports: PortDirectory,
    ) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._audit = audit
        self._ports = ports

    async def create(  # noqa: PLR0913, PLR0917 — the registration and the operator share it
        self,
        session: AsyncSession,
        user_id: UUID,
        account_id: UUID,
        kind: AccountKind,
        company: CompanyDetails,
        status: str = "pending",
    ) -> CreatedAccount:
        """Write the account, its owner membership and its kind profile in the caller's session."""
        membership_id = new_id()
        now = datetime.now(UTC)
        slug = await claim_slug(session, account_id, company.name, user_id, kind)
        await session.execute(
            update(Organization)
            .where(Organization.id == account_id)
            .values(
                status=status,
                legal_name=company.legal_name,
                inn=company.inn,
                kpp=company.kpp,
                ogrn=company.ogrn,
                address=company.address,
                city=company.city,
                contact_name=company.contact_name,
                phone=company.phone,
                email=company.email,
                updated_at=now,
            )
        )
        await session.execute(
            insert(Membership).values(
                id=membership_id,
                org_id=account_id,
                user_id=user_id,
                role=WorkspaceRole.OWNER,
                job_title=job_title_of(WorkspaceRole.OWNER).value,
            )
        )
        if kind is AccountKind.SUPPLIER:
            session.add(SupplierProfile(org_id=account_id, directory_status="new"))
        else:
            session.add(StoreProfile(org_id=account_id, profile=""))
        entry = AuditEntry(
            account_id, AuditAction.WORKSPACE_CREATED, membership_id, "workspace", account_id
        )
        await self._audit.record(session, entry)
        await self._outbox.add(session, WorkspaceCreated(org_id=account_id, owner_user_id=user_id))
        await self._outbox.add(
            session,
            MemberJoined(
                org_id=account_id,
                user_id=user_id,
                membership_id=membership_id,
                via=JoinChannel.CREATED,
            ),
        )
        return CreatedAccount(account_id, slug)

    async def provision(
        self,
        home: Home,
        account: CreatedAccount,
        user_id: UUID,
        name: str,
        kind: AccountKind,
    ) -> None:
        """Give the committed account its mailbox; a mail failure never undoes the account."""
        provisioners = self._ports.all(MAILBOX_PROVISIONER)
        if not provisioners:
            return
        try:
            await provisioners[0].provision(
                MailboxRequest(
                    home=home,
                    org_id=account.account_id,
                    user_id=user_id,
                    slug=account.slug,
                    name=name,
                    kind=kind.value,
                )
            )
        except Exception:
            log.exception("Почта аккаунта не создана", org_id=str(account.account_id))

    async def registered(self, inn: str) -> bool:
        """Whether an account of either home already holds this INN."""
        for home in active_homes():
            async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
                found = await session.scalar(
                    text("SELECT registered_company_inn(:inn)"), {"inn": inn}
                )
            if bool(found):
                return True
        return False

    async def activate(self, home: Home, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        """Open a paid account, point it at its plan and tell billing's consumers."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            changed = await session.scalar(
                update(Organization)
                .where(Organization.id == account_id, Organization.status == "pending")
                .values(status="active", plan_id=plan_id, updated_at=now)
                .returning(Organization.id)
            )
            if changed is None:
                # Already activated by a redelivered payment: nothing to do.
                return
            entry = AuditEntry(account_id, AuditAction.RESUMED, None, "account", account_id)
            await self._audit.record(session, entry)
            await self._outbox.add(session, WorkspaceResumed(org_id=account_id))
        log.info("Аккаунт активирован оплатой", account_id=str(account_id), user_id=str(user_id))
