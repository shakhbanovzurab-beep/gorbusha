"""Durable queueing of push deliveries in the database."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

import structlog
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.notifications.application.errors import invalid
from gorbusha.features.notifications.application.preferences import allowed_in_session
from gorbusha.features.notifications.domain.errors import NotificationRuleError
from gorbusha.features.notifications.domain.message import NotificationMessage, validate_dedupe_key
from gorbusha.features.notifications.infrastructure.records import (
    NotificationPreferenceRecord,
    PushDeliveryRecord,
    PushSubscriptionRecord,
)

log = structlog.stdlib.get_logger(__name__)
BATCH_SIZE: Final = 500
CATEGORY_COLUMNS: Final[Mapping[str, str]] = {
    "messages": "messages",
    "calls": "calls",
    "orders": "orders",
    "support": "support",
    "announcements": "announcements",
}


class PushQueue:
    """Writes delivery rows; the sweep task later hands them to the push worker."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def enqueue_in_session(
        self,
        session: AsyncSession,
        user_id: UUID,
        message: NotificationMessage,
        dedupe_key: str | None = None,
        expires_at: datetime | None = None,
    ) -> int:
        """Enqueue one message for the person's active subscriptions in the caller's transaction."""
        try:
            checked = message.checked
            key = validate_dedupe_key(dedupe_key)
        except NotificationRuleError as error:
            raise invalid(error) from None
        if not await allowed_in_session(session, user_id, checked.category):
            return 0
        subscription_ids = await session.scalars(
            select(PushSubscriptionRecord.id).where(
                PushSubscriptionRecord.user_id == user_id,
                PushSubscriptionRecord.disabled_at.is_(None),
            )
        )
        rows = [
            _row(subscription_id, user_id, checked, key) | {"expires_at": expires_at}
            for subscription_id in subscription_ids
        ]
        return await _insert(session, rows)

    async def enqueue_for_principal(
        self,
        principal: Principal,
        message: NotificationMessage,
        dedupe_key: str | None = None,
    ) -> int:
        """Enqueue one message for the signed-in person."""
        async with self._transactions.begin(principal.scope()) as session:
            return await self.enqueue_in_session(session, principal.user_id, message, dedupe_key)

    async def enqueue_for_user(
        self, user_id: UUID, message: NotificationMessage, dedupe_key: str | None = None
    ) -> int:
        """Enqueue one message for a person by id, used by tasks and the operator."""
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            return await self.enqueue_in_session(session, user_id, message, dedupe_key)

    async def enqueue_broadcast(
        self, message: NotificationMessage, dedupe_key: str | None = None
    ) -> int:
        """Enqueue a mass message for every active subscriber who allows its category."""
        try:
            checked = message.checked
            key = validate_dedupe_key(dedupe_key)
        except NotificationRuleError as error:
            raise invalid(error) from None
        column = CATEGORY_COLUMNS[checked.category.value]
        pref = NotificationPreferenceRecord
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            eligible = (
                await session.execute(
                    select(PushSubscriptionRecord.id, PushSubscriptionRecord.user_id)
                    .outerjoin(pref, pref.user_id == PushSubscriptionRecord.user_id)
                    .where(
                        PushSubscriptionRecord.disabled_at.is_(None),
                        or_(pref.user_id.is_(None), getattr(pref, column).is_(True)),
                    )
                )
            ).all()
            rows = [
                _row(subscription_id, user_id, checked, key)
                for subscription_id, user_id in eligible
            ]
            queued = await _insert(session, rows)
        log.info(
            "Массовая рассылка push поставлена",
            category=checked.category.value,
            queued=queued,
            subscribed=len(eligible),
        )
        return queued


def _row(
    subscription_id: UUID,
    user_id: UUID,
    message: NotificationMessage,
    dedupe_key: str | None,
) -> dict[str, Any]:
    return {
        "id": new_id(),
        "user_id": user_id,
        "subscription_id": subscription_id,
        "category": message.category.value,
        "title": message.title,
        "body": message.body,
        "url": message.url,
        "tag": message.tag,
        "dedupe_key": dedupe_key,
        "status": "queued",
        "attempts": 0,
        "run_at": datetime.now(UTC),
        "created_at": datetime.now(UTC),
    }


async def _insert(session: AsyncSession, rows: Sequence[Mapping[str, Any]]) -> int:
    inserted = 0
    for start in range(0, len(rows), BATCH_SIZE):
        batch = list(rows[start : start + BATCH_SIZE])
        result = await session.execute(
            insert(PushDeliveryRecord)
            .values(batch)
            .on_conflict_do_nothing()
            .returning(PushDeliveryRecord.id)
        )
        # nosemgrep: len-all-count — строки вернул RETURNING вставки: их число и есть число новых
        inserted += len(result.scalars().all())
    return inserted
