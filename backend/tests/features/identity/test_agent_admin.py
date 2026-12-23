"""The administrator's Leo finds a person and blocks them on a card (ADR 0098 LO-D6).

The operator finds the person by words of their name and by address; the block is planned
with the person named on the card, freezes them once — a repeat of the item changes nothing
more — and the return gives the account back. A person may not plan either.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.ai.spend.reports import SpendReports
from gorbusha.core.cache.metrics import CacheMetrics
from gorbusha.core.cache.redis_cache import RedisCache
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.application.account_states import AccountStates
from gorbusha.features.identity.application.admin_users import AdminUsers
from gorbusha.features.identity.channels.agent_admin import (
    FindPeople,
    PersonAct,
    admin_people_tools,
)
from gorbusha.features.identity.contracts import IDENTITY_EVENTS
from gorbusha.features.identity.contracts.person_accounts import PERSON_ACCOUNTS
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.doubles.business_calendar import MOSCOW
from tests.features.catalog.catalog_seats import action_items
from tests.features.identity.account_bench import account_bench
from tests.features.identity.bench_keys import DIRECTORY_KEY
from tests.features.identity.test_admin_users import RUSSIAN, named
from tests.features.identity.test_sign_in import account
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30))


def tools(db: DatabaseAccess, valkey: Redis, cache: Redis) -> tuple[Any, ...]:
    """The operator's search, block and return over the slot."""
    ports = PortDirectory()
    ports.install([PERSON_ACCOUNTS.bind(AccountDirectory())])
    directory = Directory(db.transactions, RedisCache(cache, CacheMetrics(CollectorRegistry())))
    users = AdminUsers(
        db.transactions, (directory, DIRECTORY_KEY), SpendReports(db.transactions, MOSCOW), ports
    )
    outbox = EventOutbox(EventTypes(IDENTITY_EVENTS))
    states = AccountStates(db.transactions, directory, AccountMarkers(valkey), outbox)
    return admin_people_tools(users, states, (db.transactions, action_items()))


async def test_the_operator_finds_a_person_and_blocks_them_once(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        target = await account(bench, run_slot, email=RUSSIAN)
    await named(run_slot, target, "Ivan Petrov")
    find, block, unblock = tools(db, valkey, redis_cache)
    assert isinstance(find, ReadTool)
    assert isinstance(block, WriteTool)
    assert isinstance(unblock, WriteTool)
    operator = context_of(PLATFORM_OPERATOR_ID)

    by_name = await find.run(FindPeople(query="petrov"), operator)
    by_email = await find.run(FindPeople(query=RUSSIAN), operator)
    planned = await block.plan(PersonAct(person_id=target, reason_code="fraud"), operator)
    assert isinstance(planned, PlannedEffect)
    card = await block.preview(planned, operator)
    await block.execute(planned, operator, "action-1:0")
    again = await block.execute(planned, operator, "action-1:0")
    blocked = await fetch_value(
        run_slot.claimed.connection, "SELECT state FROM users WHERE id = %s", (target,)
    )
    returned = await unblock.plan(PersonAct(person_id=target, reason_code="appeal"), operator)
    assert isinstance(returned, PlannedEffect)
    await unblock.execute(returned, operator, "action-2:0")
    active = await fetch_value(
        run_slot.claimed.connection, "SELECT state FROM users WHERE id = %s", (target,)
    )
    person = await block.plan(PersonAct(person_id=target, reason_code="x"), context_of(target))

    assert by_name.output is not None
    assert [p.id for p in by_name.output.people] == [target]
    assert by_email.output is not None
    assert [p.id for p in by_email.output.people] == [target]
    assert card.params["subject"] == f"Ivan Petrov ({RUSSIAN})"
    assert again.output is not None
    assert (blocked, active) == ("frozen", "active")
    assert isinstance(person, ToolError)
    assert person.code is ToolErrorCode.FORBIDDEN
