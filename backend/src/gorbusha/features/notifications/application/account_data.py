"""A person's push data: subscriptions, switches and the delivery log.

Erasing removes every subscription, preference row and delivery of the person; exports
leave the sealed endpoint credentials out because they are secrets, not profile data.
"""

from collections.abc import AsyncIterator
from typing import Final, cast

from sqlalchemy import Table, delete

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PersonRows, person_lines, tables_holding
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.notifications.infrastructure.records import (
    NotificationPreferenceRecord,
    PushDeliveryRecord,
    PushSubscriptionRecord,
)

OWNER: Final = "notifications"
ACCOUNT_DATA: Final = AccountDataSpec(
    owner=OWNER,
    tables=(
        TableCoverage("push_subscriptions", Treatment.ERASE),
        TableCoverage("notification_preferences", Treatment.ERASE),
        TableCoverage("push_deliveries", Treatment.ERASE),
    ),
)
SUBSCRIPTIONS: Final = cast("Table", PushSubscriptionRecord.__table__)
PREFERENCES: Final = cast("Table", NotificationPreferenceRecord.__table__)
DELIVERIES: Final = cast("Table", PushDeliveryRecord.__table__)
EXPORTED: Final = (
    PersonRows(
        SUBSCRIPTIONS,
        (
            "id", "endpoint_host", "device_name", "created_at", "updated_at",
            "last_success_at", "last_failure_at", "failure_count", "disabled_at",
            "disabled_reason",
        ),
        key="id",
    ),
    PersonRows(
        PREFERENCES,
        ("messages", "calls", "orders", "support", "announcements", "updated_at"),
        key="user_id",
    ),
    PersonRows(
        DELIVERIES,
        (
            "id", "subscription_id", "category", "title", "body", "url", "tag",
            "dedupe_key", "status", "attempts", "last_status", "last_error_code",
            "created_at", "finished_at",
        ),
        key="id",
    ),
)  # fmt: skip


class NotificationsAccountData:
    """The `core.account_data_handlers` binding of notifications."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    @property
    def owner(self) -> str:
        """The slice's declaration."""
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """One JSON Lines file per table of the person's notification data."""
        scope = TenancyScope(account.user_id)
        for rows in EXPORTED:
            lines = person_lines(self._transactions, scope, rows, account.user_id)
            yield ExportFile(f"{rows.table.name}.jsonl", lines)

    async def erase(self, account: AccountRef) -> None:
        """Delete the person's deliveries, subscriptions and switches."""
        await self.purge(account)

    async def purge(self, account: AccountRef) -> None:
        """Delete the rows in the person's scope; a repeat deletes nothing more."""
        user_id = account.user_id
        async with self._transactions.begin(TenancyScope(user_id)) as session:
            await session.execute(
                delete(PushDeliveryRecord).where(PushDeliveryRecord.user_id == user_id)
            )
            await session.execute(
                delete(PushSubscriptionRecord).where(PushSubscriptionRecord.user_id == user_id)
            )
            await session.execute(
                delete(NotificationPreferenceRecord).where(
                    NotificationPreferenceRecord.user_id == user_id
                )
            )

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """The tables still holding the person's rows."""
        scope = TenancyScope(account.user_id)
        return await tables_holding(
            self._transactions, scope, (SUBSCRIPTIONS, PREFERENCES, DELIVERIES), account.user_id
        )
