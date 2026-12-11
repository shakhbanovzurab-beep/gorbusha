"""The directory: claims, the sign-in cache with its fallback, and the claim sweep (§6)."""

from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.cache.metrics import CacheMetrics
from gorbusha.core.cache.redis_cache import RedisCache
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.application.sweeps import purge_pending, settle_claims
from gorbusha.features.identity.domain.registration import DirectoryState
from gorbusha.features.identity.infrastructure import directory as directory_module
from gorbusha.features.identity.infrastructure.directory import (
    ClaimOutcome,
    Directory,
    DirectoryRecord,
)
from gorbusha.features.identity.infrastructure.records import (
    DirectoryEntry,
    PendingRegistration,
    User,
)
from tests.features.identity.registration_bench import DirectoryUnreachable
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

ADDRESS = bytes(range(32))


def directory(transactions: Transactions, cache: Redis) -> Directory:
    return Directory(transactions, RedisCache(cache, CacheMetrics(CollectorRegistry())))


async def test_the_first_claim_wins_a_repeat_is_ours_and_another_is_refused(
    db: DatabaseAccess, redis_cache: Redis
) -> None:
    store = directory(db.transactions, redis_cache)
    first, second = new_id(), new_id()

    won = await store.claim(ADDRESS, first)
    repeated = await store.claim(ADDRESS, first)
    lost = await store.claim(ADDRESS, second)

    assert (won, repeated, lost) == (
        ClaimOutcome.WON,
        ClaimOutcome.ALREADY_OURS,
        ClaimOutcome.TAKEN,
    )
    record = await store.find_fresh(ADDRESS)
    assert record == DirectoryRecord(first, DirectoryState.CLAIMED)


async def test_an_erased_accounts_address_is_free_again(
    db: DatabaseAccess, run_slot: RunSlot, redis_cache: Redis
) -> None:
    store = directory(db.transactions, redis_cache)
    old, new = new_id(), new_id()
    await store.claim(ADDRESS, old)
    await run_slot.claimed.connection.execute("UPDATE directory_entries SET state = 'deleted'")

    outcome = await store.claim(ADDRESS, new)

    assert outcome is ClaimOutcome.WON
    assert await store.find_fresh(ADDRESS) == DirectoryRecord(new, DirectoryState.CLAIMED)


async def test_sign_in_reads_the_last_copy_when_the_directory_is_down(
    db: DatabaseAccess, redis_cache: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = directory(db.transactions, redis_cache)
    outage = directory(cast("Transactions", DirectoryUnreachable(db.transactions)), redis_cache)
    user_id = new_id()
    await store.claim(ADDRESS, user_id)
    await store.activate(ADDRESS, user_id)

    with pytest.raises(DatabaseUnavailableError):
        await outage.find(ADDRESS)
    cached = await store.find(ADDRESS)
    # Копия старше своих 60 с: свежая взялась бы из кеша, не спрашивая каталог.
    monkeypatch.setattr(directory_module, "FRESH_FOR", timedelta(0))
    fallback = await outage.find(ADDRESS)

    assert cached == fallback == DirectoryRecord(user_id, DirectoryState.ACTIVE)


async def test_the_sweep_activates_written_accounts_and_releases_the_rest(
    db: DatabaseAccess, run_slot: RunSlot, redis_cache: Redis
) -> None:
    store = directory(db.transactions, redis_cache)
    written, abandoned = new_id(), new_id()
    await store.claim(ADDRESS, written)
    await store.claim(
        bytes(reversed(range(32))),
        abandoned,
    )
    async with db.transactions.begin(TenancyScope(written)) as session:
        session.add(User(id=written, email="a@example.com", full_name="A", language="en"))
    await run_slot.claimed.connection.execute(
        "UPDATE directory_entries SET updated_at = now() - interval '11 minutes'"
    )

    settled = await settle_claims(db.transactions, store)

    assert settled == 2
    states = await fetch_rows(
        run_slot.claimed.connection, "SELECT user_id, state FROM directory_entries"
    )
    assert [(row["user_id"], row["state"]) for row in states] == [(written, "active")]


async def test_a_fresh_claim_is_left_to_its_verification(
    db: DatabaseAccess, redis_cache: Redis
) -> None:
    store = directory(db.transactions, redis_cache)
    await store.claim(
        ADDRESS,
        new_id(),
    )

    assert await settle_claims(db.transactions, store) == 0


async def test_expired_pending_registrations_are_purged(db: DatabaseAccess) -> None:
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope()) as session:
        for expires_at in (now - timedelta(minutes=1), now + timedelta(minutes=10)):
            session.add(
                PendingRegistration(
                    id=new_id(), email="b@example.com", email_hmac=ADDRESS,
                    password_hash="x", full_name="B", country="DE", language="de",
                    consent_cross_border=False, consent_marketing=False, code_hash=b"c",
                    last_sent_at=now, expires_at=expires_at,
                )
            )  # fmt: skip

    assert await purge_pending(db.transactions) == 1
    assert await purge_pending(db.transactions) == 0


async def test_freed_addresses_are_purged_after_the_window(
    db: DatabaseAccess, redis_cache: Redis
) -> None:
    now = datetime.now(UTC)
    async with db.transactions.begin(TenancyScope()) as session:
        for marker, deleted_at in ((1, now - timedelta(days=40)), (2, now - timedelta(days=1))):
            session.add(
                DirectoryEntry(
                    email_hmac=bytes([marker]) * 32, user_id=new_id(),
                    state=DirectoryState.DELETED.value, deleted_at=deleted_at,
                )
            )  # fmt: skip
    store = directory(db.transactions, redis_cache)

    assert await store.purge_deleted(now - timedelta(days=30)) == 1
    assert await store.purge_deleted(now - timedelta(days=30)) == 0
