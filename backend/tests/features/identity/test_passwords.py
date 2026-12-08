"""Changing a password keeps only this device signed in (identity plan step 3b)."""

from redis.asyncio import Redis

from gorbusha.core.kernel.homes import Home
from tests.features.identity.registration_bench import registration_bench
from tests.features.identity.test_sign_in import PASSWORD, account, login
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

NEW_PASSWORD = "a brand new passphrase"


async def test_a_change_needs_the_current_password_and_keeps_only_this_device(
    homes: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(homes.transactions, valkey, redis_cache) as bench:
        await account(bench, run_slot)
        old_token = (await login(bench))["access_token"]
        bearer = {"Authorization": f"Bearer {old_token}"}
        wrong = await bench.http.post(
            "/v1/me/password",
            json={"current_password": "nope", "new_password": NEW_PASSWORD},
            headers=bearer,
        )
        changed = await bench.http.post(
            "/v1/me/password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            headers=bearer,
        )
        new_token = changed.json()["access_token"]
        with_old = await bench.http.get("/v1/auth/me", headers=bearer)
        with_new = await bench.http.get(
            "/v1/auth/me", headers={"Authorization": f"Bearer {new_token}"}
        )

    assert (wrong.status_code, wrong.json()["error"]["code"]) == (403, "wrong_password")
    assert changed.status_code == 200
    assert with_old.status_code == 401
    assert with_new.status_code == 200
    families = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT revoke_reason FROM refresh_sessions ORDER BY created_at",
    )
    assert [row["revoke_reason"] for row in families] == ["password_change"] * 2 + [None]
