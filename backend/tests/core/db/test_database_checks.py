"""The check of the database at start and before the first transaction (ADR 0010, F1-D7, F1-D8)."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import pytest
import sqlalchemy as sa
from pydantic import SecretStr

from gorbusha.core.db.database_checks import DatabaseMisconfiguredError, DatabaseState
from gorbusha.core.db.errors import RETRY_AFTER_SECONDS, DatabaseUnavailableError
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.core.db.tcp_proxy import CountingProxy, Upstream, through
from tests.core.observability.capture import captured_logs
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot, prepare_run_slot
from tests.harness.settings import HarnessSettings
from tests.harness.slots import claim_slot

FUTURE_REVISION = "f0f0f0f0f0f0"
WRONG_PASSWORD = "not-the-application-password"
DATABASE_STATE = "gorbusha_db_state"


class ManualClock:
    """Monotonic time the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        """The current reading."""
        return self.now


@asynccontextmanager
async def database_behind_proxy(
    run_slot: RunSlot, clock: ManualClock
) -> AsyncIterator[tuple[CountingProxy, DatabaseAccess]]:
    """Access whose address leads to a proxy that drops connections until given an upstream."""
    proxy = CountingProxy(None)
    port = await proxy.start()
    url = through(slot_url(run_slot), port)
    try:
        async with open_database_access(url, ProcessShape(clock=clock)) as access:
            yield proxy, access
    finally:
        await proxy.stop()


def upstream_of(run_slot: RunSlot) -> Upstream:
    target = run_slot.claimed.targets().application
    return Upstream(target.host, target.port)


async def test_the_database_is_verified_at_the_head(run_slot: RunSlot) -> None:
    history = MigrationHistory.load()
    async with open_database_access(slot_url(run_slot)) as access:
        check = await access.gate.verify_at_start()

    assert (check.state, check.revision) == (DatabaseState.VERIFIED, history.head)


async def test_a_schema_behind_the_code_stops_the_start(run_slot: RunSlot) -> None:
    applied = MigrationHistory.load()
    ahead_of_database = MigrationHistory(
        head=FUTURE_REVISION, revisions=applied.revisions | {FUTURE_REVISION}
    )

    async with open_database_access(
        slot_url(run_slot), ProcessShape(history=ahead_of_database)
    ) as access:
        with pytest.raises(DatabaseMisconfiguredError, match="схема отстаёт от кода"):
            await access.gate.verify_at_start()


async def test_a_schema_newer_than_the_code_lets_the_previous_image_start(
    run_slot: RunSlot,
) -> None:
    older_code = MigrationHistory(head="0a0a0a0a0a0a", revisions=frozenset({"0a0a0a0a0a0a"}))

    with captured_logs() as captured:
        async with open_database_access(
            slot_url(run_slot), ProcessShape(history=older_code)
        ) as access:
            check = await access.gate.verify_at_start()

    assert check.state is DatabaseState.VERIFIED
    assert "Схема базы новее кода" in captured.text()


async def test_an_unmigrated_database_stops_the_start(harness_settings: HarnessSettings) -> None:
    claimed = await claim_slot(harness_settings, range(1, harness_settings.database_slots + 1))
    try:
        fresh = await prepare_run_slot(claimed)
        async with open_database_access(slot_url(fresh)) as access:
            with pytest.raises(DatabaseMisconfiguredError) as raised:
                await access.gate.verify_at_start()
    finally:
        await claimed.release()

    assert raised.value.check.state is DatabaseState.BEHIND
    assert "нет ревизии" in str(raised.value)


async def test_a_database_out_of_reach_does_not_stop_the_start(run_slot: RunSlot) -> None:
    async with database_behind_proxy(run_slot, ManualClock()) as (proxy, access):
        check = await access.gate.verify_at_start()

        with pytest.raises(DatabaseUnavailableError) as refused:
            async with access.transactions.begin(TenancyScope()):
                pytest.fail("транзакция в непроверенной базе не должна открыться")

    assert check.state is DatabaseState.UNREACHABLE
    assert refused.value.status == 503
    assert refused.value.code == "database_unavailable"
    assert proxy.turns == 0


async def test_a_database_that_comes_back_is_verified_before_its_first_transaction(
    run_slot: RunSlot,
) -> None:
    clock = ManualClock()
    async with database_behind_proxy(run_slot, clock) as (proxy, access):
        await access.gate.verify_at_start()
        proxy.upstream = upstream_of(run_slot)
        clock.now += RETRY_AFTER_SECONDS - 0.1
        with pytest.raises(DatabaseUnavailableError):
            # Повторная проверка — не раньше, чем через RETRY_AFTER_SECONDS после неудачной.
            await access.gate.ensure_open()
        checks_before_retry = proxy.turns

        clock.now += 0.1
        scope = TenancyScope(user_id=uuid.uuid4())
        async with access.transactions.begin(scope, read_only=True) as session:
            found = (await session.execute(sa.text("SELECT 1"))).scalar()
        state = access.registry.get_sample_value(DATABASE_STATE, {DATABASE_STATE: "verified"})

    assert checks_before_retry == 0
    assert found == 1
    assert state == 1.0


async def test_a_refused_password_is_named_in_the_check_without_the_password(
    run_slot: RunSlot,
) -> None:
    parts = urlsplit(slot_url(run_slot).get_secret_value())
    user = parts.netloc.split(":", 1)[0]
    host = parts.netloc.rsplit("@", 1)[1]
    url = SecretStr(parts._replace(netloc=f"{user}:{WRONG_PASSWORD}@{host}").geturl())

    async with open_database_access(url) as access:
        check = await access.gate.verify_at_start()

    assert check.state is DatabaseState.UNREACHABLE
    assert check.failure is not None
    assert "authentication failed" in check.failure
    assert "authentication failed" in check.describe()
    assert WRONG_PASSWORD not in check.describe()
