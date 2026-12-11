"""Passwords: a person changes their own, the admin assigns a new one (ADR 0095).

There is no self-service reset: the admin opens every account and hands its password over,
so a forgotten password comes back through the admin. A change or an assignment ends every
session of the account: the token version goes up, every family is revoked, and the account
marker in Valkey makes live access tokens fail on their next request. A change keeps the
person signed in on the device that made it, with a new family.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.application import form_errors as errors
from gorbusha.features.identity.application.client_facts import ClientFacts
from gorbusha.features.identity.application.sessions import IssuedTokens, Sessions
from gorbusha.features.identity.contracts import (
    OperatorActed,
    OperatorAction,
    Principal,
    SessionsRevoked,
)
from gorbusha.features.identity.domain.accounts import AccountState
from gorbusha.features.identity.domain.passwords import new_password_problem
from gorbusha.features.identity.domain.sessions import ClientKind
from gorbusha.features.identity.infrastructure.account_markers import AccountMarker, AccountMarkers
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.records import User
from gorbusha.features.identity.infrastructure.session_records import RefreshSession


@dataclass(frozen=True, slots=True)
class PasswordServices:
    """What the password routes work with."""

    transactions: Transactions
    hasher: PasswordHasher
    markers: AccountMarkers
    outbox: EventOutbox
    sessions: Sessions


class Passwords:
    """Change a password with the current one; assign one for the admin."""

    def __init__(self, services: PasswordServices) -> None:
        self._services = services

    async def assign(self, user_id: UUID, new_password: str) -> None:
        """The admin's new password for a person; every session of theirs ends."""
        services = self._services
        _check_new(new_password)
        password_hash = await services.hasher.hash(new_password)
        async with services.transactions.begin(TenancyScope(user_id)) as session:
            user = await session.get(User, user_id, with_for_update=True)
            if user is None:
                raise AppError("user_not_found", HTTPStatus.NOT_FOUND)
            user.password_hash = password_hash
            await self._end_sessions(session, user, OperatorAction.PASSWORD_ASSIGNED.value)
            await services.outbox.add(
                session,
                OperatorActed(
                    target_user_id=user_id,
                    action=OperatorAction.PASSWORD_ASSIGNED,
                    reason_code="password_assigned",
                ),
            )
        await self._mark(user)

    async def change(
        self, principal: Principal, current: str | None, new_password: str, client: ClientFacts
    ) -> IssuedTokens:
        """Change the password; every other session ends, this device gets a new one."""
        services = self._services
        _check_new(new_password)
        async with services.transactions.begin(principal.scope(), read_only=True) as session:
            stored = await session.get(User, principal.user_id)
        if stored is None:
            raise AppError("user_not_found", HTTPStatus.UNAUTHORIZED)
        if stored.password_hash is not None and not await services.hasher.verify(
            current or "", stored.password_hash
        ):
            raise AppError("wrong_password", HTTPStatus.FORBIDDEN)
        password_hash = await services.hasher.hash(new_password)
        async with services.transactions.begin(principal.scope()) as session:
            user = await session.get(User, principal.user_id, with_for_update=True)
            if user is None:
                raise AppError("user_not_found", HTTPStatus.UNAUTHORIZED)
            user.password_hash = password_hash
            await self._end_sessions(session, user, "password_change")
            tokens = await services.sessions.open(session, user, ClientKind.WEB, client)
        await self._mark(user)
        return tokens

    async def _end_sessions(self, session: AsyncSession, user: User, reason: str) -> None:
        user.token_version += 1
        now = datetime.now(UTC)
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason=reason)
        )
        await self._services.outbox.add(session, SessionsRevoked(user_id=user.id))

    async def _mark(self, user: User) -> None:
        marker = AccountMarker(user.token_version, AccountState(user.state))
        await self._services.markers.write(user.id, marker)


def _check_new(password: str) -> None:
    problem = new_password_problem(password)
    if problem is not None:
        raise errors.invalid(problem.value)
