"""Alerting's consumers: a business event becomes one queued alert (F5-D5).

The handler only queues the delivery task in the event's delivery transaction; the mark
written there makes a redelivered event queue nothing. With `ALERTING_ENABLED` off the
event is accepted and logged, and nothing is queued.
"""

from datetime import timedelta
from typing import Any, Final, Protocol

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.events import UserSpendExceeded
from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.alerting.channels.tasks import POST_ALERT, AlertPayload
from gorbusha.features.alerting.domain.alerts import (
    BusinessAlert,
    account_deleted,
    analytics_drift,
    model_tier_proposed,
    model_unlisted,
    sales_inquiry,
    spend_exceeded,
)
from gorbusha.features.analytics.contracts import ProjectionDrift
from gorbusha.features.billing.contracts.events import SalesInquiryReceived
from gorbusha.features.identity.contracts import AccountDeleted
from gorbusha.features.studio.contracts.events import DisabledBy, ModelDisabled, ModelTierProposed

DEADLINE: Final = timedelta(seconds=30)
log = structlog.stdlib.get_logger(__name__)


class TaskQueueing(Protocol):
    """Queues a task; the process's `TaskSender`."""

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        """Queue one run of the task; return its task id."""
        ...


class BusinessAlerts:
    """Turns received events into queued alerts, or only logs them while alerting is off."""

    def __init__(self, tasks: TaskQueueing, site: str, *, enabled: bool) -> None:
        self._tasks = tasks
        self._site = site
        self._enabled = enabled

    async def raise_alert(self, received: ReceivedEvent[Any], alert: BusinessAlert) -> None:
        """Queue the alert of the event."""
        if not self._enabled:
            log.info("Оповещение не отправлено: ALERTING_ENABLED выключен", kind=alert.kind)
            return
        payload = AlertPayload(
            home=received.scope.home,
            user_id=received.scope.user_id,
            event_id=received.event_id,
            occurred_at=received.occurred_at,
            alert=alert,
        )
        await self._tasks.send(POST_ALERT, payload)

    async def spend_exceeded(
        self, session: AsyncSession, received: ReceivedEvent[UserSpendExceeded]
    ) -> None:
        """A ticket: one person's AI spend today passed the threshold."""
        del session
        event = received.event
        alert = spend_exceeded(
            self._site, event.user_id, event.day, event.spend_micro_usd, event.threshold_micro_usd
        )
        await self.raise_alert(received, alert)

    async def account_deleted(
        self, session: AsyncSession, received: ReceivedEvent[AccountDeleted]
    ) -> None:
        """A notice: a person's data is erased."""
        del session
        await self.raise_alert(received, account_deleted(self._site, received.event.user_id))

    async def sales_inquiry(
        self, session: AsyncSession, received: ReceivedEvent[SalesInquiryReceived]
    ) -> None:
        """A notice: a person asked sales about a custom-priced plan."""
        del session
        event = received.event
        await self.raise_alert(received, sales_inquiry(self._site, event.user_id, event.team_size))

    async def analytics_drift(
        self, session: AsyncSession, received: ReceivedEvent[ProjectionDrift]
    ) -> None:
        """A ticket when a projected day disagreed with its source."""
        del session
        event = received.event
        await self.raise_alert(received, analytics_drift(self._site, event.day, event.accounts))

    async def model_disabled(
        self, session: AsyncSession, received: ReceivedEvent[ModelDisabled]
    ) -> None:
        """A ticket when OpenRouter dropped a model; the admin's own switch is not news."""
        del session
        event = received.event
        if event.reason is DisabledBy.ADMIN:
            return
        await self.raise_alert(received, model_unlisted(self._site, event.model_id))

    async def tier_proposed(
        self, session: AsyncSession, received: ReceivedEvent[ModelTierProposed]
    ) -> None:
        """A ticket: a model's price proposes another tier for the admin to decide."""
        del session
        event = received.event
        alert = model_tier_proposed(self._site, event.model_id, event.confirmed, event.proposed)
        await self.raise_alert(received, alert)

    def subscriptions(self) -> tuple[EventSubscription[Any], ...]:
        """One consumer per event kind; the names are the keys of their delivery marks."""
        return (
            EventSubscription(
                consumer="alerting.user_spend_ticket",
                event=UserSpendExceeded,
                queue=TaskQueue.DEFAULT,
                deadline=DEADLINE,
                handle=self.spend_exceeded,
            ),
            EventSubscription(
                consumer="alerting.account_deleted_notice",
                event=AccountDeleted,
                queue=TaskQueue.DEFAULT,
                deadline=DEADLINE,
                handle=self.account_deleted,
            ),
            EventSubscription(
                consumer="alerting.sales_inquiry_notice",
                event=SalesInquiryReceived,
                queue=TaskQueue.DEFAULT,
                deadline=DEADLINE,
                handle=self.sales_inquiry,
            ),
            EventSubscription(
                consumer="alerting.analytics_drift_ticket",
                event=ProjectionDrift,
                queue=TaskQueue.DEFAULT,
                deadline=DEADLINE,
                handle=self.analytics_drift,
            ),
            EventSubscription(
                consumer="alerting.model_unlisted_ticket",
                event=ModelDisabled,
                queue=TaskQueue.DEFAULT,
                deadline=DEADLINE,
                handle=self.model_disabled,
            ),
            EventSubscription(
                consumer="alerting.tier_proposed_ticket",
                event=ModelTierProposed,
                queue=TaskQueue.DEFAULT,
                deadline=DEADLINE,
                handle=self.tier_proposed,
            ),
        )
