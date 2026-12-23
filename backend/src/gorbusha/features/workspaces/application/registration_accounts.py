"""An account whose registration payment was made: it opens and goes to its plan."""

from datetime import UTC, datetime
from uuid import UUID

import structlog
from sqlalchemy import update

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry, AuditLog
from gorbusha.features.workspaces.contracts.events import WorkspaceResumed
from gorbusha.features.workspaces.infrastructure.organization_records import Organization

log = structlog.stdlib.get_logger(__name__)


class RegistrationAccountsService:
    """Activates the pending account of a registration after its payment."""

    def __init__(self, transactions: Transactions, outbox: EventOutbox, audit: AuditLog) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._audit = audit

    async def activate(self, user_id: UUID, account_id: UUID, plan_id: UUID) -> None:
        """Open a paid account, point it at its plan and tell billing's consumers."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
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
