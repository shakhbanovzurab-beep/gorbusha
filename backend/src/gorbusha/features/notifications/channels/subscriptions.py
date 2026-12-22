"""Consumers of support, messaging and order facts that become push notifications."""

from datetime import timedelta
from typing import Any, Final, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.messaging.contracts import MessageSent
from gorbusha.features.notifications.application.payloads import FanoutPayload
from gorbusha.features.notifications.application.queue import PushQueue
from gorbusha.features.notifications.channels.tasks import FANOUT_PUSH
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.texts import support_reply_message
from gorbusha.features.orders.contracts import OrderStatusChanged
from gorbusha.features.support.contracts import SupportReplied
from gorbusha.features.workspaces.contracts import ACCOUNT_READER

CALL_MESSAGE: Final = "call"
DEADLINE: Final = timedelta(seconds=30)


def subscriptions(
    queue: PushQueue, tasks: TaskSender, ports: PortDirectory
) -> tuple[EventSubscription[Any], ...]:
    """The three event consumers, by names that never change."""

    async def support_replied(
        session: AsyncSession, received: ReceivedEvent[SupportReplied]
    ) -> None:
        event = received.event
        if event.author != "support" or event.opened_by is None:
            return
        profile = await ports.get(ACCOUNT_PROFILE_READER).profile(session, event.opened_by)
        language = None if profile is None else profile.language
        panel = await _support_panel(session, event.opened_by, event.account_id, ports)
        message = support_reply_message(language, event.number, panel)
        await queue.enqueue_in_session(
            session, event.opened_by, message, f"support.reply:{received.event_id}"
        )

    async def message_sent(session: AsyncSession, received: ReceivedEvent[MessageSent]) -> None:
        event = received.event
        if event.kind == CALL_MESSAGE:
            # О звонке уже сказал его собственный push (ADR 0112).
            return
        store = event.sender_org_id == event.store_org_id
        recipient = event.supplier_org_id if store else event.store_org_id
        target: Literal["dashboard", "store"] = "dashboard" if store else "store"
        payload = FanoutPayload(
            org_id=recipient,
            recipient_org_id=recipient,
            target_panel=target,
            category=NotificationCategory.MESSAGES,
            dedupe_key=f"messaging.message:{received.event_id}",
            exclude_user_id=event.sender_user_id,
            conversation_id=event.conversation_id,
            sender_org_id=event.sender_org_id,
        )
        await tasks.send(FANOUT_PUSH, payload)

    async def order_status_changed(
        session: AsyncSession, received: ReceivedEvent[OrderStatusChanged]
    ) -> None:
        await enqueue_order_status(tasks, received)

    return (
        EventSubscription(
            consumer="notifications.support_reply",
            event=SupportReplied,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=support_replied,
            scope=_support_scope,
        ),
        EventSubscription(
            consumer="notifications.message_sent",
            event=MessageSent,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=message_sent,
        ),
        EventSubscription(
            consumer="notifications.order_status",
            event=OrderStatusChanged,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=order_status_changed,
        ),
    )


async def enqueue_order_status(
    tasks: TaskSender, received: ReceivedEvent[OrderStatusChanged]
) -> None:
    """Queue the status change to the counterpart; an expiry reaches both sides."""
    event = received.event
    targets: tuple[tuple[UUID, Literal["dashboard", "store"]], ...]
    if event.actor_side == "supplier":
        targets = ((event.store_org_id, "store"),)
    elif event.actor_side == "store":
        targets = ((event.supplier_org_id, "dashboard"),)
    else:
        targets = ((event.store_org_id, "store"), (event.supplier_org_id, "dashboard"))
    for recipient, target in targets:
        payload = FanoutPayload(
            org_id=recipient,
            recipient_org_id=recipient,
            target_panel=target,
            category=NotificationCategory.ORDERS,
            dedupe_key=f"orders.status:{received.event_id}",
            status=event.to_status,
        )
        await tasks.send(FANOUT_PUSH, payload)


async def _support_panel(
    session: AsyncSession, user_id: UUID, account_id: UUID, ports: PortDirectory
) -> str:
    memberships = await ports.get(ACCOUNT_READER).memberships(session, user_id)
    for membership in memberships:
        if membership.org_id == account_id:
            return "store" if membership.kind.value == "store" else "dashboard"
    return "dashboard"


def _support_scope(event: SupportReplied, scope: TenancyScope) -> TenancyScope:
    if event.opened_by is None:
        return scope
    return TenancyScope(event.opened_by)
