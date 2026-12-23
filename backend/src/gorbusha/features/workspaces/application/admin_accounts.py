"""The operator's account status: payment received, block and unblock (G0.4, GB-D9, ADR 0123).

A store pays for access in cash to the platform's owner; the operator then opens the pending
account. Block freezes one account, not the person: their other account stays open. The
account's row is read under the account's own tenancy scope, locked, and its status moved.
Every change writes one workspace audit row with no actor — the platform's admin is not a
member of the account.
"""

from http import HTTPStatus
from typing import Final
from uuid import UUID

from gorbusha.core.access.accounts import AccountStatus
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.contracts import AuditAction, AuditEntry, AuditLog
from gorbusha.features.workspaces.infrastructure.organization_records import Organization

# Причина в журнале: аккаунт открыла оплата, принятая владельцем платформы.
PAYMENT_RECEIVED: Final = "payment_received"


class AdminAccounts:
    """Changes the marketplace status of one account, audited."""

    def __init__(self, transactions: Transactions, audit: AuditLog) -> None:
        self._transactions = transactions
        self._audit = audit

    async def confirm_payment(self, account_id: UUID) -> None:
        """Open an account that awaited its payment; a repeat changes nothing."""
        await self._move(
            account_id,
            AccountStatus.PENDING,
            AccountStatus.ACTIVE,
            AuditAction.RESUMED,
            PAYMENT_RECEIVED,
        )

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
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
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
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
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
