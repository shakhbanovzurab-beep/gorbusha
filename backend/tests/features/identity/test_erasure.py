"""The erasure saga after the window: nothing of the person remains (ID-D5, step 7a)."""

from collections.abc import AsyncIterator
from uuid import UUID

import pytest
from prometheus_client import CollectorRegistry
from psycopg import sql
from redis.asyncio import Redis

from gorbusha.core.account_data.handlers import (
    ACCOUNT_DATA_HANDLERS,
    AccountDataHandler,
    AccountRef,
    ExportFile,
)
from gorbusha.core.email.account_data import CoreAccountData
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.identity.application.account_data import IdentityAccountData
from gorbusha.features.identity.application.erasure import Erasure
from gorbusha.features.identity.contracts import IDENTITY_EVENTS
from gorbusha.features.identity.infrastructure.deletion_metrics import DeletionMetrics
from tests.core.storage.adapters import slot_storage
from tests.features.identity.registration_bench import (
    BenchOptions,
    RegistrationBench,
    registration_bench,
)
from tests.features.identity.test_deletion import ask, events
from tests.features.identity.test_profile import bearer, png
from tests.features.identity.test_sign_in import EMAIL, PASSWORD, account, login
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.harness.shared_services import SlotBucket
from tests.support.unused_objects import UNUSED_UPLOADS

ERASED_TABLES = (
    "user_consents", "refresh_sessions", "login_events", "password_reset_tokens",
    "user_identities", "account_deletions", "email_messages", "email_suppressions",
)  # fmt: skip


class Flaky:
    """A handler whose first runs fail as an outage would."""

    def __init__(self, inner: AccountDataHandler, failures: int) -> None:
        self._inner = inner
        self._failures = failures
        self.calls = 0

    @property
    def owner(self) -> str:
        return self._inner.owner

    def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        return self._inner.export(account)

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        return await self._inner.remains(account)

    async def erase(self, account: AccountRef) -> None:
        self.calls += 1
        if self.calls <= self._failures:
            message = "хранилище не ответило"
            raise ConnectionError(message)
        await self._inner.erase(account)


class Planting:
    """Identity's handler that leaves an avatar and an unsubscription behind after erasing."""

    def __init__(
        self, inner: AccountDataHandler, storage: ObjectStorage, run_slot: RunSlot
    ) -> None:
        self._inner = inner
        self._storage = storage
        self._run_slot = run_slot

    @property
    def owner(self) -> str:
        return self._inner.owner

    def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        return self._inner.export(account)

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        return await self._inner.remains(account)

    async def erase(self, account: AccountRef) -> None:
        await self._inner.erase(account)
        key = f"avatars/{account.user_id}/late.webp"
        await self._storage.put(key, b"RIFF", content_type="image/webp")
        await self._run_slot.claimed.connection.execute(
            "INSERT INTO email_suppressions (user_id, kind, source) "
            "VALUES (%s, 'newsletter', 'link')",
            (account.user_id,),
        )


def erasure_of(
    bench: RegistrationBench, db: DatabaseAccess, objects: ObjectStorage,
    core: AccountDataHandler | None = None, registry: CollectorRegistry | None = None,
) -> Erasure:  # fmt: skip
    transactions = db.transactions
    identity = IdentityAccountData(
        transactions, bench.services.directory, (objects, UNUSED_UPLOADS)
    )
    return erasure_with(db, (core or CoreAccountData(transactions), identity), registry)


def erasure_with(
    db: DatabaseAccess,
    handlers: tuple[AccountDataHandler, AccountDataHandler],
    registry: CollectorRegistry | None = None,
) -> Erasure:
    ports = PortDirectory()
    ports.install([ACCOUNT_DATA_HANDLERS.bind(handler) for handler in handlers])
    outbox = EventOutbox(EventTypes(list(IDENTITY_EVENTS)))
    metrics = DeletionMetrics(registry or CollectorRegistry())
    return Erasure(db.transactions, ports, outbox, metrics)


def leftovers(registry: CollectorRegistry, owner: str) -> float | None:
    return registry.get_sample_value(
        "gorbusha_identity_erasure_leftovers_total", {"handler": owner}
    )


async def due_deletion(bench: RegistrationBench, run_slot: RunSlot) -> UUID:
    """An account with an avatar and a consent change whose deletion window has passed."""
    user_id = await account(bench, run_slot)
    headers = bearer((await login(bench))["access_token"])
    await bench.http.put("/v1/me/avatar", content=png(), headers=headers)
    await bench.http.patch("/v1/me", headers=headers, json={"consents": {"marketing": True}})
    await ask(bench, headers["Authorization"].removeprefix("Bearer "))
    await run_slot.claimed.connection.execute(
        "UPDATE account_deletions SET requested_at = requested_at - interval '8 days', "
        "erase_at = erase_at - interval '8 days', run_at = run_at - interval '8 days'"
    )
    return user_id


def bucket_objects(bucket: SlotBucket) -> ObjectStorage:
    return slot_storage(bucket).objects


async def test_on_day_8_nothing_of_the_person_remains_and_the_address_is_free(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis,
    bucket: SlotBucket,
) -> None:  # fmt: skip
    objects = bucket_objects(bucket)
    options = BenchOptions(objects=objects)
    async with registration_bench(db.transactions, valkey, redis_cache, options) as bench:
        erased = await due_deletion(bench, run_slot)
        archive = f"exports/{erased}/archive.zip"
        await objects.put(archive, b"PK", content_type="application/zip")
        registry = CollectorRegistry()
        erasure = erasure_of(bench, db, objects, registry=registry)
        due = await erasure.start_due()
        for user_id in due:
            await erasure.erase(AccountRef(user_id))
        stale = await bench.http.post("/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
        again = await account(bench, run_slot)
        avatars = [item async for item in objects.list_objects("avatars/")]
        archives = [item async for item in objects.list_objects("exports/")]

    connection = run_slot.claimed.connection
    rows_of = sql.SQL("SELECT 1 FROM {} WHERE user_id = %s")
    left = {
        table: len(await fetch_rows(connection, rows_of.format(sql.Identifier(table)), (erased,)))
        for table in ERASED_TABLES
    }
    [user] = await fetch_rows(
        connection, "SELECT email, password_hash, state FROM users WHERE id = %s", (erased,)
    )
    directory = await fetch_rows(
        run_slot.claimed.connection, "SELECT user_id, state FROM directory_entries"
    )
    assert due == [erased]
    assert stale.status_code == 401
    assert left == dict.fromkeys(ERASED_TABLES, 0)
    assert user == {
        "email": f"deleted-{erased.hex}@deleted.invalid", "password_hash": None, "state": "deleted",
    }  # fmt: skip
    assert avatars == []
    assert archives == []
    assert [(row["user_id"], row["state"]) for row in directory] == [(again, "active")]
    assert "identity.account.deleted" in await events(run_slot)
    assert (leftovers(registry, "identity"), leftovers(registry, "core")) == (None, None)


async def test_data_left_after_the_erasure_is_counted_and_the_erasure_still_ends(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis,
    bucket: SlotBucket,
) -> None:  # fmt: skip
    objects = bucket_objects(bucket)
    options = BenchOptions(objects=objects)
    registry = CollectorRegistry()
    async with registration_bench(db.transactions, valkey, redis_cache, options) as bench:
        erased = await due_deletion(bench, run_slot)
        transactions = db.transactions
        identity = IdentityAccountData(
            transactions, bench.services.directory, (objects, UNUSED_UPLOADS)
        )
        planting = Planting(identity, objects, run_slot)
        erasure = erasure_with(db, (CoreAccountData(transactions), planting), registry)
        await erasure.start_due()
        await erasure.erase(AccountRef(erased))
        remains = await identity.remains(AccountRef(erased))

    assert remains == ("avatars/",)
    assert leftovers(registry, "identity") == 1
    assert leftovers(registry, "core") == 1
    assert "identity.account.deleted" in await events(run_slot)


async def test_a_handler_failing_twice_then_succeeding_leaves_one_result(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis,
    bucket: SlotBucket,
) -> None:  # fmt: skip
    objects = bucket_objects(bucket)
    options = BenchOptions(objects=objects)
    async with registration_bench(db.transactions, valkey, redis_cache, options) as bench:
        erased = await due_deletion(bench, run_slot)
        flaky = Flaky(CoreAccountData(db.transactions), failures=2)
        erasure = erasure_of(bench, db, objects, flaky)
        await erasure.start_due()
        target = AccountRef(erased)
        for _ in range(2):
            with pytest.raises(ConnectionError):
                await erasure.erase(target)
        await erasure.erase(target)
        await erasure.erase(target)

    connection = run_slot.claimed.connection
    [user] = await fetch_rows(connection, "SELECT state FROM users WHERE id = %s", (erased,))
    deleted = [name for name in await events(run_slot) if name == "identity.account.deleted"]
    assert flaky.calls == 3
    assert user["state"] == "deleted"
    assert deleted == ["identity.account.deleted"]


async def test_a_sign_in_holding_the_account_keeps_the_saga_from_starting(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis,
    bucket: SlotBucket,
) -> None:  # fmt: skip
    objects = bucket_objects(bucket)
    options = BenchOptions(objects=objects)
    async with registration_bench(db.transactions, valkey, redis_cache, options) as bench:
        erased = await due_deletion(bench, run_slot)
        erasure = erasure_of(bench, db, objects)
        connection = run_slot.claimed.connection
        async with connection.transaction():
            await connection.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (erased,))
            held = await erasure.start_due()
        await connection.execute("UPDATE account_deletions SET run_at = now()")
        free = await erasure.start_due()

    assert held == []
    assert free == [erased]
