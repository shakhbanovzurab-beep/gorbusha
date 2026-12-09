"""The operator's account status: block and unblock (G0.4, GB-D9).

Block freezes one account, not the person: their other account stays open. The account's
home is found by trying each home under the account's own tenancy scope, then the row is
locked and its status moved. Every change writes one workspace audit row with no actor —
the platform's admin is not a member of the account.
"""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry, AuditLog
from gorbusha.features.workspaces.domain.accounts import AccountStatus
from gorbusha.features.workspaces.infrastructure.organization_records import Organization


class AdminAccounts:
    """Changes the marketplace status of one account, audited."""

    def __init__(self, transactions: HomeTransactions, audit: AuditLog) -> None:
        self._transactions = transactions
        self._audit = audit

    async def block(self, account_id: UUID, reason: str) -> None:
        """Freeze an active account; a repeat changes nothing."""
        await self._change(account_id, AccountStatus.FROZEN, AuditAction.ACCOUNT_BLOCKED, reason)

    async def unblock(self, account_id: UUID, reason: str) -> None:
        """Return a frozen account; a repeat changes nothing."""
        await self._change(account_id, AccountStatus.ACTIVE, AuditAction.ACCOUNT_UNBLOCKED, reason)

    async def restrict(self, account_id: UUID, reason: str) -> None:
        """Pause an active account temporarily; trading stops until it is reinstated."""
        await self._move(
            account_id,
            AccountStatus.ACTIVE,
            AccountStatus.PAUSED,
            AuditAction.SUSPENDED,
            reason,
        )

    async def reinstate(self, account_id: UUID, reason: str) -> None:
        """Return a paused account to active."""
        await self._move(
            account_id,
            AccountStatus.PAUSED,
            AccountStatus.ACTIVE,
            AuditAction.RESUMED,
            reason,
        )

    async def _move(
        self,
        account_id: UUID,
        source: AccountStatus,
        target: AccountStatus,
        action: AuditAction,
        reason: str,
    ) -> None:
        """Move an account from the named state, refusing any other."""
        home = await self._home_of(account_id)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            account = await session.get(Organization, account_id, with_for_update=True)
            if account is None:
                raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
            current = AccountStatus(account.status)
            if current is target:
                return
            if current is not source:
                raise AppError("account_state_conflict", HTTPStatus.CONFLICT)
            account.status = target.value
            await self._audit.record(
                session,
                AuditEntry(account_id, action, None, "account", account_id, reason),
            )

    async def _change(
        self,
        account_id: UUID,
        target: AccountStatus,
        action: AuditAction,
        reason: str,
    ) -> None:
        home = await self._home_of(account_id)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            account = await session.get(Organization, account_id, with_for_update=True)
            if account is None:
                raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
            current = AccountStatus(account.status)
            if current is target:
                return
            if {current, target} != {AccountStatus.ACTIVE, AccountStatus.FROZEN}:
                raise AppError("account_state_conflict", HTTPStatus.CONFLICT)
            account.status = target.value
            await self._audit.record(
                session,
                AuditEntry(
                    account_id,
                    action,
                    None,
                    "account",
                    account_id,
                    reason,
                ),
            )

    async def _home_of(self, account_id: UUID) -> Home:
        """The home that holds the account; the account's own scope admits reading it."""
        for home in active_homes():
            async with self._transactions.begin(
                TenancyScope(home, org_id=account_id), read_only=True
            ) as session:
                found = await session.scalar(
                    select(Organization.id).where(Organization.id == account_id)
                )
            if found is not None:
                return home
        raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
