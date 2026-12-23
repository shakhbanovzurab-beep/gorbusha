"""An account's deletion window hides its memberships and a cancel restores them (ADR 0053 p. 4)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import cast

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.identity.contracts import AccountDeletionCancelled, AccountDeletionScheduled
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.application.account_visibility import (
    AccountEvent,
    apply_account_event,
)
from gorbusha.features.workspaces.channels.consumers import AccountWindow
from gorbusha.features.workspaces.channels.tasks import (
    APPLY_ACCOUNT_EVENT,
    AccountVisibilityPayload,
)
from gorbusha.features.workspaces.contracts import Viewer
from tests.features.workspaces.probe_resources import NOTES
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.isolation import canonical_world, write_world

NOW = datetime(2026, 10, 17, 12, tzinfo=UTC)


async def visible_to(db: DatabaseAccess, user: uuid.UUID) -> set[uuid.UUID]:
    async with db.transactions.begin(TenancyScope(user), read_only=True) as session:
        query = sa.select(NOTES.table.c.id).where(
            AccountAccessPolicy().readable(NOTES, Viewer(user))
        )
        return set(await session.scalars(query))


async def test_an_account_in_its_deletion_window_reads_nothing_until_the_cancel(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("meeting")
    connection = run_slot.claimed.connection
    await write_world(connection, NOTES, canon.world)
    alice, bob = canon.people["alice"], canon.people["bob"]
    before, colleague = await visible_to(db, alice), await visible_to(db, bob)

    await apply_account_event(db.transactions, AccountEvent(alice, hidden=True, occurred_at=NOW))
    hidden = await visible_to(db, alice)
    await apply_account_event(
        db.transactions,
        AccountEvent(alice, hidden=False, occurred_at=NOW + timedelta(days=1)),
    )

    # Скрытому человеку остаётся личное; строки аккаунта коллега видел и видит.
    assert hidden == {
        row.id for row in canon.world.rows if (row.owner, row.org_id) == (alice, None)
    }
    assert await visible_to(db, alice) == before
    assert await visible_to(db, bob) == colleague
    assert (
        await fetch_value(connection, "SELECT state FROM memberships WHERE user_id = %s", (alice,))
        == "active"
    )


async def test_an_older_event_delivered_late_changes_nothing(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("file")
    connection = run_slot.claimed.connection
    await write_world(connection, NOTES, canon.world)
    bob = canon.people["bob"]

    await apply_account_event(db.transactions, AccountEvent(bob, hidden=False, occurred_at=NOW))
    await apply_account_event(
        db.transactions,
        AccountEvent(bob, hidden=True, occurred_at=NOW - timedelta(hours=1)),
    )
    await apply_account_event(db.transactions, AccountEvent(bob, hidden=True, occurred_at=NOW))

    assert (
        await fetch_value(connection, "SELECT state FROM memberships WHERE user_id = %s", (bob,))
        == "active"
    )


class Queued:
    def __init__(self) -> None:
        self.sent: list[tuple[str, TaskPayload]] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        self.sent.append((task.name, payload))
        return "task"


async def test_identity_s_events_queue_the_task_with_their_time() -> None:
    queued, user = Queued(), uuid.uuid4()
    window = AccountWindow(queued)
    scope = TenancyScope(user)
    erase_at = NOW + timedelta(days=7)

    scheduled = AccountDeletionScheduled(user_id=user, erase_at=erase_at)
    cancelled = AccountDeletionCancelled(user_id=user)
    # Сессия доставки обработчику не нужна: он только ставит задачу.
    session = cast("AsyncSession", None)

    await window.scheduled(session, ReceivedEvent(scheduled, uuid.uuid4(), 1, NOW, scope))
    await window.cancelled(session, ReceivedEvent(cancelled, uuid.uuid4(), 1, NOW, scope))

    expected = [
        AccountVisibilityPayload(user_id=user, hidden=True, occurred_at=NOW),
        AccountVisibilityPayload(user_id=user, hidden=False, occurred_at=NOW),
    ]
    assert queued.sent == [(APPLY_ACCOUNT_EVENT.name, payload) for payload in expected]
    assert {s.consumer for s in window.subscriptions()} == {
        "workspaces.hide_memberships",
        "workspaces.restore_memberships",
    }
