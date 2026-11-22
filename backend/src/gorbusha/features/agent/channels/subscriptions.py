"""Agent's consumers of events, by names that never change: a workspace's departure marks the
person's threads of it and its deletion erases them all (agent plan §3.5 flow 5, step 4); the
slice's own completed turn sends its thread's title and compaction when due (step 5b); an
approved item's effect in its slice joins the action's audit trail (step 9a); a withdrawn
consent to improve the models erases the person's evaluation cases (step 11a)."""

from datetime import timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.agent.application.action_audit import audit_item
from gorbusha.features.agent.application.after_turn import AfterTurn
from gorbusha.features.agent.application.case_care import consent_changed
from gorbusha.features.agent.application.departures import Departures, scope_of_departure
from gorbusha.features.agent.contracts.events import TurnCompleted
from gorbusha.features.identity.contracts import ConsentChanged
from gorbusha.features.workspaces.contracts.events import MemberRemoved, WorkspaceDeleted

DEADLINE: Final = timedelta(seconds=30)
# Стирание идёт по людям пространства, каждый в своей транзакции.
ERASURE_DEADLINE: Final = timedelta(minutes=2)


def subscriptions(
    departures: Departures, after_turn: AfterTurn
) -> tuple[EventSubscription[Any], ...]:
    """A departed member's threads of the workspace, a deleted workspace's threads, and the
    work after a completed turn."""

    async def follow_turn(session: AsyncSession, received: ReceivedEvent[TurnCompleted]) -> None:
        await after_turn.follow(session, received.event, received.scope.home)

    async def follow(session: AsyncSession, received: ReceivedEvent[MemberRemoved]) -> None:
        await departures.follow(session, received.event, received.occurred_at)

    async def withdraw_cases(
        session: AsyncSession, received: ReceivedEvent[ConsentChanged]
    ) -> None:
        await consent_changed(session, received.event)

    async def erase_with_workspace(
        session: AsyncSession, received: ReceivedEvent[WorkspaceDeleted]
    ) -> None:
        del session
        await departures.erase_workspace(received.scope.home, received.event.org_id)

    return (
        EventSubscription(
            consumer="agent.follow_departure",
            event=MemberRemoved,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=follow,
            scope=scope_of_departure,
        ),
        EventSubscription(
            consumer="agent.after_turn",
            event=TurnCompleted,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=follow_turn,
        ),
        EventSubscription(
            consumer="agent.audit_action_item",
            event=ActionItemExecuted,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=audit_item,
        ),
        EventSubscription(
            consumer="agent.withdraw_cases",
            event=ConsentChanged,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=withdraw_cases,
        ),
        EventSubscription(
            consumer="agent.erase_with_workspace",
            event=WorkspaceDeleted,
            queue=TaskQueue.DEFAULT,
            deadline=ERASURE_DEADLINE,
            handle=erase_with_workspace,
        ),
    )
