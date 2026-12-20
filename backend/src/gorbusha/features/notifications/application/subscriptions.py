"""Managing a person's browser push subscriptions."""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.notifications.application.errors import invalid
from gorbusha.features.notifications.application.models import PushSubscriptionView
from gorbusha.features.notifications.domain.errors import NotificationRuleError
from gorbusha.features.notifications.domain.subscription import (
    PushSubscriptionDraft,
    endpoint_hash,
    validate_endpoint,
)
from gorbusha.features.notifications.infrastructure.records import PushSubscriptionRecord
from gorbusha.features.notifications.infrastructure.sealing import PushSealer


def subscription_view(record: PushSubscriptionRecord) -> PushSubscriptionView:
    """The public metadata of one subscription; credentials are not exposed."""
    return PushSubscriptionView(
        id=record.id,
        device_name=record.device_name,
        created_at=record.created_at,
        updated_at=record.updated_at,
        last_success_at=record.last_success_at,
        last_failure_at=record.last_failure_at,
    )


class PushSubscriptions:
    """Registers, lists and removes one person's subscriptions."""

    def __init__(self, transactions: Transactions, sealer: PushSealer) -> None:
        self._transactions = transactions
        self._sealer = sealer

    async def list(self, principal: Principal) -> tuple[PushSubscriptionView, ...]:
        """The person's active subscriptions, oldest first."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            rows = await session.scalars(
                select(PushSubscriptionRecord)
                .where(
                    PushSubscriptionRecord.user_id == principal.user_id,
                    PushSubscriptionRecord.disabled_at.is_(None),
                )
                .order_by(PushSubscriptionRecord.created_at, PushSubscriptionRecord.id)
            )
            return tuple(subscription_view(row) for row in rows)

    async def register(
        self, principal: Principal, draft: PushSubscriptionDraft
    ) -> PushSubscriptionView:
        """Upsert the browser subscription for this person and device."""
        if not self._sealer.ready:
            raise AppError("push_not_configured", HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            checked = draft.checked
        except NotificationRuleError as error:
            raise invalid(error) from None
        sealed = self._sealer.seal(checked)
        now = datetime.now(UTC)
        values = {
            "id": new_id(),
            "user_id": principal.user_id,
            "endpoint_hash": checked.endpoint_hash,
            "endpoint_host": checked.endpoint_host,
            "device_name": checked.device_name,
            "secret_sealed": sealed,
            "created_at": now,
            "updated_at": now,
            "failure_count": 0,
        }
        updates = {
            "endpoint_host": checked.endpoint_host,
            "device_name": checked.device_name,
            "secret_sealed": sealed,
            "updated_at": now,
            "failure_count": 0,
            "disabled_at": None,
            "disabled_reason": None,
        }
        async with self._transactions.begin(principal.scope()) as session:
            # Один браузерный endpoint принадлежит одному человеку: при смене аккаунта
            # прежняя подписка снимается до вставки новой, и старые уведомления не придут.
            await session.execute(
                text("SELECT claim_push_endpoint(:hash)"), {"hash": checked.endpoint_hash}
            )
            row = (
                await session.execute(
                    insert(PushSubscriptionRecord)
                    .values(**values)
                    .on_conflict_do_update(
                        index_elements=[PushSubscriptionRecord.endpoint_hash], set_=updates
                    )
                    .returning(PushSubscriptionRecord)
                )
            ).scalar_one()
            return subscription_view(row)

    async def remove(self, principal: Principal, subscription_id: UUID) -> None:
        """Delete one subscription of the person; another person's id answers 404."""
        async with self._transactions.begin(principal.scope()) as session:
            found = await session.scalar(
                delete(PushSubscriptionRecord)
                .where(
                    PushSubscriptionRecord.id == subscription_id,
                    PushSubscriptionRecord.user_id == principal.user_id,
                )
                .returning(PushSubscriptionRecord.id)
            )
        if found is None:
            raise AppError("push_subscription_not_found", HTTPStatus.NOT_FOUND)

    async def unregister(self, principal: Principal, raw_endpoint: str) -> None:
        """Remove the person's subscription for an endpoint; absent or invalid is a no-op."""
        try:
            endpoint = validate_endpoint(raw_endpoint)
        except NotificationRuleError:
            return
        async with self._transactions.begin(principal.scope()) as session:
            await session.execute(
                delete(PushSubscriptionRecord).where(
                    PushSubscriptionRecord.user_id == principal.user_id,
                    PushSubscriptionRecord.endpoint_hash == endpoint_hash(endpoint),
                )
            )
