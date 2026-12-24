"""A change of `FERNET_KEY` reaches every stored secret, whichever slice keeps it (ADR 0127)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Final, cast

import pytest_asyncio
from cryptography.fernet import Fernet
from prometheus_client import CollectorRegistry
from pydantic import SecretStr
from sqlalchemy import LargeBinary
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.composition.metadata import application_metadata
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.crypto.reencryption import (
    UNDECRYPTABLE,
    PassResult,
    SecretMetrics,
    SecretReencryption,
)
from gorbusha.core.crypto.sealed_columns import SEALED_INFO_KEY, sealed_tables
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.composition.sealed_rows import ROWS, seed, stored
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

TABLES: Final = sealed_tables(application_metadata().sorted_tables)
COLUMNS: Final = sum(len(table.columns) for table in TABLES)
OLD, NEW = (SecretStr(Fernet.generate_key().decode()) for _ in range(2))
# Двоичные столбцы, где лежит не шифртекст: хеши необратимы, смена ключа их не касается.
HASHES: Final = {
    "agent_decisions.state_hash",
    "directory_entries.email_hmac",
    "free_plan_devices.device_hash",
    "invitations.token_sha256",
    "refresh_sessions.current_id_hash",
    "refresh_sessions.previous_id_hash",
    "storage_files.sha256",
}


@pytest_asyncio.fixture
async def command(run_slot: RunSlot, db: DatabaseAccess) -> AsyncIterator[DatabaseAccess]:
    """The database as `gorbusha secrets renew` opens it; the tables are emptied after."""
    del db
    shape = ProcessShape(role=ProcessRole.SECRETS)
    async with open_database_access(slot_url(run_slot), shape) as access:
        await access.gate.verify_at_start()
        yield access


def key_pass(
    access: DatabaseAccess, ring: FernetKeyRing, registry: CollectorRegistry | None = None
) -> SecretReencryption:
    metrics = SecretMetrics(registry or CollectorRegistry())
    return SecretReencryption(access.transactions, ring, TABLES, metrics)


def test_every_binary_column_is_sealed_or_a_known_hash() -> None:
    binary = {
        f"{table.name}.{column.name}"
        for table in application_metadata().sorted_tables
        for column in table.columns
        if isinstance(column.type, LargeBinary) and SEALED_INFO_KEY not in column.info
    }

    assert binary == HASHES, (
        "новый двоичный столбец: шифртекст объявите через sealed_column, хеш внесите в HASHES"
    )


def test_every_sealed_table_has_a_row_in_the_key_pass_test() -> None:
    assert set(ROWS) == {table.name for table in TABLES}


async def test_a_key_change_renews_every_sealed_column(
    run_slot: RunSlot, command: DatabaseAccess
) -> None:
    connection = run_slot.claimed.connection
    await seed(connection, TABLES, FernetKeyRing(OLD).encrypt)
    ring = FernetKeyRing(NEW, (OLD,))

    first = await key_pass(command, ring).run()
    second = await key_pass(command, ring).run()

    active = FernetKeyRing(NEW)
    kept = await stored(connection, TABLES)
    assert first == PassResult(checked=COLUMNS, renewed=COLUMNS)
    assert first.complete
    assert second == PassResult(checked=COLUMNS)
    assert {name: active.decrypt(value) for name, value in kept.items()} == {
        name: name for name in kept
    }


async def test_a_secret_no_key_opens_is_counted_and_kept(
    run_slot: RunSlot, command: DatabaseAccess
) -> None:
    connection = run_slot.claimed.connection
    await seed(connection, TABLES, FernetKeyRing(OLD).encrypt)
    before = await stored(connection, TABLES)
    registry = CollectorRegistry()

    # Старый ключ убран до перешифровки.
    result = await key_pass(command, FernetKeyRing(NEW), registry).run()

    assert result == PassResult(checked=COLUMNS, lost=COLUMNS)
    assert not result.complete
    assert await stored(connection, TABLES) == before
    assert registry.get_sample_value(UNDECRYPTABLE, {"table": "mailboxes"}) == 1


class ChangedMeanwhile:
    """Transactions during which an operator replaces a secret, just before the first write."""

    def __init__(self, transactions: Transactions, change: Callable[[], Awaitable[None]]) -> None:
        self._transactions = transactions
        self._change = change
        self._changed = False

    @asynccontextmanager
    async def begin(
        self, scope: TenancyScope, *, read_only: bool = False, sweep: bool = False
    ) -> AsyncIterator[AsyncSession]:
        if not read_only and not self._changed:
            self._changed = True
            await self._change()
        async with self._transactions.begin(scope, read_only=read_only, sweep=sweep) as session:
            yield session


async def test_a_secret_changed_during_the_pass_keeps_its_new_value(
    run_slot: RunSlot, command: DatabaseAccess
) -> None:
    connection = run_slot.claimed.connection
    await seed(connection, TABLES, FernetKeyRing(OLD).encrypt)
    fresh = FernetKeyRing(NEW).encrypt("новый токен")

    async def replace_the_provider_key() -> None:
        await connection.execute("UPDATE ai_provider_keys SET ciphertext = %s", (fresh,))

    transactions = ChangedMeanwhile(command.transactions, replace_the_provider_key)
    ring, metrics = FernetKeyRing(NEW, (OLD,)), SecretMetrics(CollectorRegistry())
    [provider_keys] = [table for table in TABLES if table.name == "ai_provider_keys"]

    result = await SecretReencryption(
        cast("Transactions", transactions), ring, (provider_keys,), metrics
    ).run()

    assert result == PassResult(checked=1, missed=1)
    assert not result.complete
    assert await stored(connection, (provider_keys,)) == {"ai_provider_keys.ciphertext": fresh}
