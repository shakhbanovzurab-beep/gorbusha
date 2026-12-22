"""A person's notification switches: read with defaults, saved field by field."""

from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.notifications.domain.categories import (
    NotificationCategory,
    NotificationPreferences,
)
from gorbusha.features.notifications.infrastructure.records import NotificationPreferenceRecord

COLUMNS: Final = {
    NotificationCategory.MESSAGES: "messages",
    NotificationCategory.CALLS: "calls",
    NotificationCategory.ORDERS: "orders",
    NotificationCategory.SUPPORT: "support",
    NotificationCategory.ANNOUNCEMENTS: "announcements",
}


def preferences_of(record: NotificationPreferenceRecord | None) -> NotificationPreferences:
    """The saved switches, or every switch on when the person never changed any."""
    if record is None:
        return NotificationPreferences()
    return NotificationPreferences(
        messages=record.messages,
        calls=record.calls,
        orders=record.orders,
        support=record.support,
        announcements=record.announcements,
    )


async def allowed_in_session(
    session: AsyncSession, user_id: UUID, category: NotificationCategory
) -> bool:
    """Whether the person allows this kind of push, read inside the caller's transaction."""
    record = await session.get(NotificationPreferenceRecord, user_id)
    return preferences_of(record).allows(category)


class NotificationPreferencesService:
    """Reads and writes a person's notification switches."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def read(self, scope: TenancyScope) -> NotificationPreferences:
        """The person's switches; a missing row means every switch is on."""
        if scope.user_id is None:
            message = "настройки уведомлений читаются от имени человека"
            raise ValueError(message)
        async with self._transactions.begin(scope, read_only=True) as session:
            return preferences_of(await session.get(NotificationPreferenceRecord, scope.user_id))

    async def change(
        self, principal: Principal, changes: Mapping[str, object]
    ) -> NotificationPreferences:
        """Save the named switches in one transaction; unknown fields are refused first."""
        async with self._transactions.begin(principal.scope()) as session:
            record = await session.get(
                NotificationPreferenceRecord, principal.user_id, with_for_update=True
            )
            wanted = preferences_of(record).with_changes(changes)
            values = asdict(wanted) | {"updated_at": datetime.now(UTC)}
            await session.execute(
                insert(NotificationPreferenceRecord)
                .values(user_id=principal.user_id, **values)
                .on_conflict_do_update(
                    index_elements=[NotificationPreferenceRecord.user_id], set_=values
                )
            )
        return wanted


async def preference_records(
    session: AsyncSession, user_ids: list[UUID]
) -> dict[UUID, NotificationPreferenceRecord]:
    """The stored rows of the given people, those that exist."""
    if not user_ids:
        return {}
    rows = await session.scalars(
        select(NotificationPreferenceRecord).where(
            NotificationPreferenceRecord.user_id.in_(user_ids)
        )
    )
    return {row.user_id: row for row in rows}
