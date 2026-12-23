"""Slow statements: counted, logged without values and at most once a minute."""

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from structlog.testing import capture_logs

from gorbusha.core.db.slow_statements import (
    LOG_EVERY_SECONDS,
    REMEMBERED_STATEMENTS,
    SlowStatements,
)
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.harness.database_access import DatabaseAccess

SECRET = "a-value-that-must-not-reach-a-log"
SLEEP = text("SELECT pg_sleep(0.6), CAST(:value AS text)")


def slow(registry: CollectorRegistry, operation: str) -> float:
    labels = {"operation": operation}
    return registry.get_sample_value("gorbusha_db_slow_statements_total", labels) or 0.0


async def test_a_slow_statement_is_counted_and_logged_without_values(db: DatabaseAccess) -> None:
    registry = CollectorRegistry()
    SlowStatements(registry).watch(db.databases.engine())

    with capture_logs() as lines:
        async with db.transactions.begin(TenancyScope(), read_only=True) as session:
            await session.execute(text("SELECT 1"))
            await session.execute(SLEEP, {"value": SECRET})

    [line] = [line for line in lines if line["event"] == "Медленный запрос к базе"]
    assert "pg_sleep" in line["statement"]
    assert SECRET not in str(line)
    assert line["seconds"] >= 0.6
    assert slow(registry, "SELECT") == 1
    count = registry.get_sample_value(
        "gorbusha_db_statement_seconds_count", {"operation": "SELECT"}
    )
    assert count is not None
    assert count >= 2


async def test_a_statement_the_server_broke_off_is_timed_too(db: DatabaseAccess) -> None:
    registry = CollectorRegistry()
    SlowStatements(registry).watch(db.databases.engine())

    async with db.databases.engine().connect() as connection:
        await connection.execute(text("SET LOCAL statement_timeout = '600ms'"))
        with pytest.raises(DBAPIError):
            await connection.execute(text("SELECT pg_sleep(5)"))

    assert slow(registry, "SELECT") == 1


def test_one_statement_is_logged_once_a_minute() -> None:
    now = 100.0
    registry = CollectorRegistry()
    statements = SlowStatements(registry, clock=lambda: now)

    with capture_logs() as lines:
        statements.record("SELECT a", 1.0)
        statements.record("SELECT a", 1.0)
        statements.record("VACUUM", 1.0)
        now += LOG_EVERY_SECONDS
        statements.record("SELECT a", 1.0)

    assert [line["statement"] for line in lines] == ["SELECT a", "VACUUM", "SELECT a"]
    assert slow(registry, "SELECT") == 3
    assert slow(registry, "OTHER") == 1


def test_the_remembered_statements_stay_bounded() -> None:
    statements = SlowStatements(CollectorRegistry())

    with capture_logs() as lines:
        for number in range(REMEMBERED_STATEMENTS + 10):
            statements.record(f"SELECT {number}", 1.0)

    assert len(lines) == REMEMBERED_STATEMENTS + 10
