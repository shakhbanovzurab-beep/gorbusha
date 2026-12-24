"""How grants end beyond a disconnect: a deleted workspace and an erased account
(connectors plan §3.5)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.connectors.application.account_data import ConnectorsAccountData
from gorbusha.features.connectors.channels.subscriptions import scope_of_workspace, subscriptions
from gorbusha.features.connectors.domain.catalogue import App, Provider
from gorbusha.features.connectors.infrastructure.store.records import (
    ConnectionRecord,
    GrantRecord,
)
from gorbusha.features.workspaces.contracts.events import WorkspaceDeleted
from tests.features.connectors.connect_bench import connect_bench
from tests.features.connectors.lifecycle_bench import LifecycleBench, lifecycle

__all__ = ["connect_bench", "lifecycle"]


async def test_a_deleted_workspace_s_installations_end(lifecycle: LifecycleBench) -> None:
    admin, org = uuid.uuid4(), uuid.uuid4()
    lifecycle.connect.workspaces.admins[org] = {admin}
    await lifecycle.connect.finish(
        await lifecycle.connect.start(admin, App.SLACK, org), "ok:team-1",
        provider=Provider.SLACK,
    )  # fmt: skip
    _registry, _http, outbox = lifecycle.connect.wiring
    (subscription,) = subscriptions(outbox)
    event = WorkspaceDeleted(org_id=org)
    received = ReceivedEvent(event, uuid.uuid4(), 1, datetime.now(UTC), TenancyScope())
    scope = scope_of_workspace(event, TenancyScope())

    for _ in range(2):
        async with lifecycle.connect.db.transactions.begin(scope) as session:
            await subscription.handle(session, received)

    async with lifecycle.connect.db.transactions.begin(scope, read_only=True) as session:
        assert await session.scalar(select(func.count()).select_from(ConnectionRecord)) == 0
        statuses = (await session.execute(select(GrantRecord.status))).scalars().all()
    assert statuses == ["revoking"]


async def test_an_erased_account_s_grants_are_revoked_first(lifecycle: LifecycleBench) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    await lifecycle.connected(person, App.GOOGLE_CALENDAR)
    lifecycle.connect.workspaces.admins[org] = {person}
    await lifecycle.connect.finish(
        await lifecycle.connect.start(person, App.SLACK, org), "ok:team-2",
        provider=Provider.SLACK,
    )  # fmt: skip
    handler = ConnectorsAccountData(lifecycle.connect.db.transactions, lifecycle.revoker)

    await handler.erase(AccountRef(person))

    assert lifecycle.connect.provider.revoked == ["refresh-anna"]
    assert await handler.remains(AccountRef(person)) == ()
    workspace = TenancyScope(person, org)
    async with lifecycle.connect.db.transactions.begin(workspace, read_only=True) as session:
        assert await session.scalar(select(func.count()).select_from(ConnectionRecord)) == 1
