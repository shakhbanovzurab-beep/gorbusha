"""Durable push delivery: claim due rows, lease one attempt, classify and retry."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Protocol
from uuid import UUID

import structlog
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.crypto.key_ring import UndecryptableCiphertextError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.notifications.application.delivery_rules import (
    outcome_label,
    values_for,
)
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.delivery import (
    SENDING_LEASE,
    SWEEP_LEASE,
    OutcomeKind,
    PushOutcome,
)
from gorbusha.features.notifications.domain.errors import NotificationRuleError
from gorbusha.features.notifications.domain.message import NotificationMessage
from gorbusha.features.notifications.infrastructure.metrics import NotificationMetrics
from gorbusha.features.notifications.infrastructure.records import (
    PushDeliveryRecord,
    PushSubscriptionRecord,
)
from gorbusha.features.notifications.infrastructure.sealing import (
    PushCredentials,
    PushSealer,
)

log = structlog.stdlib.get_logger(__name__)
SWEEP_LIMIT: Final = 100
KEEP_FINISHED: Final = timedelta(days=30)
PENDING: Final = or_(
    PushDeliveryRecord.status == "queued",
    and_(
        PushDeliveryRecord.status == "sending",
        PushDeliveryRecord.sending_until <= func.now(),
    ),
)


class PushGateway(Protocol):
    """Sends one payload to one subscription."""

    async def send(self, credentials: PushCredentials, payload: str) -> PushOutcome:
        """POST the payload and classify the result."""
        ...


@dataclass(frozen=True, slots=True)
class ClaimedDelivery:
    """A due delivery handed to the worker."""

    delivery_id: UUID
    user_id: UUID


@dataclass(frozen=True, slots=True)
class PreparedAttempt:
    """What the task needs outside its first transaction."""

    attempts: int
    payload: str
    credentials: PushCredentials
    category: NotificationCategory


class PushDelivery:
    """Sweeps, sends and purges the push notification queue."""

    def __init__(
        self,
        transactions: Transactions,
        sealer: PushSealer,
        gateway: PushGateway | None,
        metrics: NotificationMetrics,
    ) -> None:
        self._transactions = transactions
        self._sealer = sealer
        self._gateway = gateway
        self._metrics = metrics

    async def claim(self) -> tuple[ClaimedDelivery, ...]:
        """Lease due rows to the sweep and queue their send tasks."""
        if self._gateway is None or not self._sealer.ready:
            return ()
        due = (
            select(PushDeliveryRecord.id)
            .where(PENDING, PushDeliveryRecord.run_at <= func.now())
            .order_by(PushDeliveryRecord.run_at, PushDeliveryRecord.id)
            .limit(SWEEP_LIMIT)
            .with_for_update(skip_locked=True)
        )
        async with self._transactions.begin(TenancyScope(), sweep=True) as session:
            rows = (
                await session.execute(
                    update(PushDeliveryRecord)
                    .where(PushDeliveryRecord.id.in_(due))
                    .values(run_at=func.now() + SWEEP_LEASE)
                    .returning(PushDeliveryRecord.id, PushDeliveryRecord.user_id)
                )
            ).all()
        return tuple(ClaimedDelivery(row.id, row.user_id) for row in rows)

    async def send(self, delivery_id: UUID, scope: TenancyScope) -> None:
        """Run one attempt if no other worker is holding the row."""
        if self._gateway is None or not self._sealer.ready:
            return
        prepared = await self._prepare(delivery_id, scope)
        if prepared is None:
            return
        outcome = await self._gateway.send(prepared.credentials, prepared.payload)
        await self._finish(delivery_id, scope, prepared, outcome)

    async def _prepare(self, delivery_id: UUID, scope: TenancyScope) -> PreparedAttempt | None:
        now = datetime.now(UTC)
        async with self._transactions.begin(scope) as session:
            delivery = (
                await session.execute(
                    update(PushDeliveryRecord)
                    .where(
                        PushDeliveryRecord.id == delivery_id,
                        PushDeliveryRecord.user_id == scope.user_id,
                        PENDING,
                    )
                    .values(
                        status="sending",
                        sending_until=now + SENDING_LEASE,
                        run_at=now + SENDING_LEASE,
                        attempts=PushDeliveryRecord.attempts + 1,
                    )
                    .returning(PushDeliveryRecord)
                )
            ).scalar_one_or_none()
            if delivery is None:
                return None
            subscription = await session.get(PushSubscriptionRecord, delivery.subscription_id)
            if subscription is None or subscription.disabled_at is not None:
                await self._finish_missing(session, delivery)
                return None
            try:
                message = NotificationMessage(
                    title=delivery.title,
                    body=delivery.body,
                    url=delivery.url,
                    category=NotificationCategory(delivery.category),
                    tag=delivery.tag,
                ).checked
                payload = message.payload()
                credentials = self._sealer.open(subscription.secret_sealed)
            except NotificationRuleError, ValueError, KeyError, UndecryptableCiphertextError:
                await self._finish_missing(session, delivery, "payload")
                return None
            return PreparedAttempt(
                delivery.attempts, payload, credentials, NotificationCategory(delivery.category)
            )

    async def _finish_missing(
        self, session: AsyncSession, delivery: PushDeliveryRecord, code: str = "subscription_gone"
    ) -> None:
        now = datetime.now(UTC)
        await session.execute(
            update(PushDeliveryRecord)
            .where(
                PushDeliveryRecord.id == delivery.id,
                PushDeliveryRecord.attempts == delivery.attempts,
            )
            .values(
                status="expired" if code == "subscription_gone" else "failed",
                finished_at=now,
                sending_until=None,
                last_error_code=code,
            )
        )
        self._metrics.counted(
            delivery.category, "expired" if code == "subscription_gone" else "failed"
        )
        log.warning(
            "Push-уведомление пропущено: подписка или данные недоступны",
            delivery_id=str(delivery.id),
            error_code=code,
            category=delivery.category,
        )

    async def _finish(
        self,
        delivery_id: UUID,
        scope: TenancyScope,
        prepared: PreparedAttempt,
        outcome: PushOutcome,
    ) -> None:
        now = datetime.now(UTC)
        async with self._transactions.begin(scope) as session:
            current = (
                await session.execute(
                    update(PushDeliveryRecord)
                    .where(
                        PushDeliveryRecord.id == delivery_id,
                        PushDeliveryRecord.user_id == scope.user_id,
                        PushDeliveryRecord.status == "sending",
                        PushDeliveryRecord.attempts == prepared.attempts,
                    )
                    .values(**values_for(outcome, prepared.attempts, now))
                    .returning(PushDeliveryRecord)
                )
            ).scalar_one_or_none()
            if current is None:
                return
            await self._touch_subscription(session, current.subscription_id, outcome, now)
            if outcome.kind is OutcomeKind.EXPIRED:
                await session.execute(
                    delete(PushDeliveryRecord).where(
                        PushDeliveryRecord.subscription_id == current.subscription_id,
                        PushDeliveryRecord.id != delivery_id,
                        PushDeliveryRecord.status.in_(("queued", "sending")),
                    )
                )
        self._report(current, prepared, outcome)

    async def _touch_subscription(
        self,
        session: AsyncSession,
        subscription_id: UUID,
        outcome: PushOutcome,
        now: datetime,
    ) -> None:
        values: dict[str, Any]
        if outcome.kind is OutcomeKind.SENT:
            values = {"last_success_at": now, "last_failure_at": None, "failure_count": 0}
        elif outcome.kind is OutcomeKind.EXPIRED:
            values = {
                "disabled_at": now,
                "disabled_reason": "gone",
                "last_failure_at": now,
                "failure_count": PushSubscriptionRecord.failure_count + 1,
            }
        else:
            values = {
                "last_failure_at": now,
                "failure_count": PushSubscriptionRecord.failure_count + 1,
            }
        await session.execute(
            update(PushSubscriptionRecord)
            .where(PushSubscriptionRecord.id == subscription_id)
            .values(**values)
        )

    def _report(
        self, row: PushDeliveryRecord, prepared: PreparedAttempt, outcome: PushOutcome
    ) -> None:
        result = outcome_label(prepared.attempts, outcome)
        self._metrics.counted(prepared.category, result)
        if result == "sent":
            log.info(
                "Push-уведомление доставлено", delivery_id=str(row.id),
                category=prepared.category.value,
            )  # fmt: skip
        elif result == "expired":
            log.warning(
                "Подписка push устарела и отключена", delivery_id=str(row.id),
                category=prepared.category.value,
            )  # fmt: skip
        elif result in {"retried", "failed"}:
            log.warning(
                "Push-уведомление не доставлено",
                delivery_id=str(row.id),
                category=prepared.category.value,
                attempts=prepared.attempts,
                http_status=outcome.http_status,
                error_code=outcome.error_code,
            )

    async def purge(self) -> int:
        """Delete deliveries finished more than 30 days ago and old disabled subscriptions."""
        async with self._transactions.begin(TenancyScope(), sweep=True) as session:
            removed = await session.execute(
                delete(PushDeliveryRecord).where(
                    PushDeliveryRecord.finished_at < func.now() - KEEP_FINISHED
                )
            )
            await session.execute(
                delete(PushSubscriptionRecord).where(
                    PushSubscriptionRecord.disabled_at < func.now() - KEEP_FINISHED
                )
            )
        count = int(getattr(removed, "rowcount", 0) or 0)
        log.info("Старые push-уведомления удалены", rows=count)
        return count
