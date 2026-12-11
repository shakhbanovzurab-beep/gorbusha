"""The admin deletes an account at once (ADR 0095): no 7-day window, no email to the person.

One transaction moves the person to `deleting`, bumps the token version, ends every session,
writes the erasure saga's row already `erasing` and the audit event. After the commit the
Valkey marker closes every live access token and the erasure task is queued now, so the
account leaves the admin's list at once and its data goes owner by owner (ID-D5). A repeat
on an account already being deleted changes nothing.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

import structlog
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts import OperatorActed, OperatorAction, SessionsRevoked
from gorbusha.features.identity.domain.accounts import AccountState
from gorbusha.features.identity.domain.deletion import DeletionState
from gorbusha.features.identity.infrastructure.account_markers import AccountMarker, AccountMarkers
from gorbusha.features.identity.infrastructure.deletion_records import AccountDeletion
from gorbusha.features.identity.infrastructure.records import User
from gorbusha.features.identity.infrastructure.session_records import RefreshSession

# Аккаунт уже стирается или стёрт: повтор ничего не меняет.
GONE: Final = frozenset({AccountState.DELETING, AccountState.DELETED})
REASON: Final = "admin"
# Таблица требует стирания позже запроса (erase_after_request): окно администратора — секунда.
ADMIN_WINDOW: Final = timedelta(seconds=1)
log = structlog.stdlib.get_logger(__name__)


class AdminDeletions:
    """Starts the erasure of an account on the admin's order."""

    def __init__(
        self,
        transactions: Transactions,
        markers: AccountMarkers,
        outbox: EventOutbox,
        queue_erasure: Callable[[UUID], Awaitable[object]],
    ) -> None:
        self._transactions = transactions
        self._markers = markers
        self._outbox = outbox
        # Ставит задачу стирания аккаунта в очередь (identity.erase_account).
        self._queue_erasure = queue_erasure

    async def delete(self, user_id: UUID) -> None:
        """Close the account now and queue its erasure."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            user = await session.get(User, user_id, with_for_update=True)
            if user is None:
                raise AppError("user_not_found", HTTPStatus.NOT_FOUND)
            if AccountState(user.state) in GONE:
                return
            user.state = AccountState.DELETING
            user.token_version += 1
            await session.execute(
                update(RefreshSession)
                .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
                .values(revoked_at=now, revoke_reason=OperatorAction.ACCOUNT_DELETED.value)
            )
            values = {
                "state": DeletionState.ERASING.value, "requested_at": now,
                "erase_at": now + ADMIN_WINDOW, "run_at": now, "cancelled_at": None,
                "started_at": now, "erased_owners": [],
            }  # fmt: skip
            await session.execute(
                insert(AccountDeletion)
                .values(user_id=user_id, **values)
                .on_conflict_do_update(index_elements=[AccountDeletion.user_id], set_=values)
            )
            await self._outbox.add(session, SessionsRevoked(user_id=user_id))
            await self._outbox.add(
                session,
                OperatorActed(
                    target_user_id=user_id,
                    action=OperatorAction.ACCOUNT_DELETED,
                    reason_code=REASON,
                ),
            )
            version = user.token_version
        await self._markers.write(user_id, AccountMarker(version, AccountState.DELETING))
        # Обход стираний (каждые 30 с) подхватит строку и сам, если задача не ушла.
        await self._queue_erasure(user_id)
        log.info("Администратор удалил аккаунт", user_id=str(user_id))
