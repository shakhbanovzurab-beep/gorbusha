"""The admin opens accounts and assigns passwords; nobody registers on their own (ADR 0095)."""

import pytest
from redis.asyncio import Redis

from gorbusha.core.kernel.ids import new_id
from tests.features.identity.account_bench import (
    SAMPLE_WORDS,
    AccountBench,
    BenchOptions,
    account_bench,
    open_account,
)
from tests.features.identity.admin_bench import sign_in_admin
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

EMAIL = "operator.account@example.com"
PASSWORD = "an account password"


def opening(kind: str, *, awaiting_payment: bool = False) -> dict[str, object]:
    """The admin's form for a supplier or a store."""
    return {
        "kind": kind, "email": EMAIL, "password": PASSWORD, "full_name": "Иван Петров",
        "company_name": "ТехноСнаб", "awaiting_payment": awaiting_payment,
    }  # fmt: skip


async def operator_actions(run_slot: RunSlot) -> list[dict[str, object]]:
    """The admin's actions as the outbox carries them to the audit log."""
    return await fetch_rows(
        run_slot.claimed.connection,
        "SELECT payload->>'action' AS action, payload->>'reason_code' AS reason_code "
        "FROM outbox_messages WHERE event_type = 'identity.operator.acted' ORDER BY occurred_at",
    )


async def login(bench: AccountBench, password: str) -> int:
    answer = await bench.http.post("/v1/auth/login", json={"email": EMAIL, "password": password})
    return answer.status_code


@pytest.mark.parametrize(
    "case",
    [
        (opening("supplier"), {"kind": "supplier", "status": "active"}),
        (opening("store"), {"kind": "store", "status": "active"}),
        (opening("store", awaiting_payment=True), {"kind": "store", "status": "pending"}),
    ],
)
async def test_the_admin_opens_an_account_that_signs_in(
    db: DatabaseAccess,
    run_slot: RunSlot,
    valkey: Redis,
    redis_cache: Redis,
    case: tuple[dict[str, object], dict[str, str]],
) -> None:
    form, expected = case
    async with account_bench(
        db.transactions, valkey, redis_cache, BenchOptions(create_account=True)
    ) as bench:
        await sign_in_admin(bench.http)
        opened = await bench.http.post("/v1/admin/accounts", json=form)
        signed_in = await login(bench, PASSWORD)

    assert opened.status_code == 201, opened.text
    assert signed_in == 200
    connection = run_slot.claimed.connection
    organizations = await fetch_rows(connection, "SELECT kind, status, name FROM organizations")
    users = await fetch_rows(
        connection, "SELECT id, email, state, email_verified_at IS NOT NULL AS verified FROM users"
    )
    assert organizations == [{**expected, "name": "ТехноСнаб"}]
    assert users == [{"id": users[0]["id"], "email": EMAIL, "state": "active", "verified": True}]
    assert str(users[0]["id"]) == opened.json()["user_id"]
    assert await operator_actions(run_slot) == [
        {"action": "account_opened", "reason_code": expected["kind"]}
    ]


async def test_a_supplier_never_awaits_a_payment(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        await sign_in_admin(bench.http)
        refused = await bench.http.post(
            "/v1/admin/accounts", json=opening("supplier", awaiting_payment=True)
        )

    assert (refused.status_code, refused.json()["error"]["code"]) == (
        422,
        "payment_for_stores_only",
    )


async def test_a_taken_address_and_a_short_password_are_refused(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        await open_account(bench, EMAIL)
        await sign_in_admin(bench.http)
        taken = await bench.http.post("/v1/admin/accounts", json=opening("store"))
        short = await bench.http.post(
            "/v1/admin/accounts",
            json={**opening("store"), "email": "other@example.com", "password": "short"},
        )

    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "email_registered")
    assert short.status_code == 422


async def test_only_the_admin_opens_accounts_and_assigns_passwords(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        user_id = await open_account(bench, EMAIL)
        opened = await bench.http.post("/v1/admin/accounts", json=opening("store"))
        assigned = await bench.http.post(
            f"/v1/admin/users/{user_id}/password", json={"password": "a new long password"}
        )

    assert opened.status_code == assigned.status_code == 401


async def test_an_assigned_password_replaces_the_old_and_ends_every_session(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        user_id = await open_account(bench, EMAIL)
        before = await bench.http.post(
            "/v1/auth/login", json={"email": EMAIL, "password": SAMPLE_WORDS}
        )
        token = before.json()["access_token"]
        bench.http.cookies.clear()
        await sign_in_admin(bench.http)
        assigned = await bench.http.post(
            f"/v1/admin/users/{user_id}/password", json={"password": PASSWORD}
        )
        old_session = await bench.http.get(
            "/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        old_password = await login(bench, SAMPLE_WORDS)
        new_password = await login(bench, PASSWORD)

    assert assigned.status_code == 204, assigned.text
    assert old_session.status_code == 401
    assert (old_password, new_password) == (401, 200)
    actions = await operator_actions(run_slot)
    assert {"action": "password_assigned", "reason_code": "password_assigned"} in actions


async def test_the_admin_deletes_an_account_at_once(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        user_id = await open_account(bench, EMAIL)
        await sign_in_admin(bench.http)
        deleted = await bench.http.delete(f"/v1/admin/users/{user_id}")
        repeated = await bench.http.delete(f"/v1/admin/users/{user_id}")
        listed = await bench.http.get("/v1/admin/users")
        signed_in = await login(bench, SAMPLE_WORDS)
        unknown = await bench.http.delete(f"/v1/admin/users/{new_id()}")
        erasures = list(bench.erasures)

    assert (deleted.status_code, repeated.status_code) == (204, 204)
    assert erasures == [user_id]
    assert str(user_id) not in {item["id"] for item in listed.json()["items"]}
    assert signed_in == 403
    assert unknown.status_code == 404
    connection = run_slot.claimed.connection
    assert await fetch_rows(connection, "SELECT state FROM users") == [{"state": "deleting"}]
    assert await fetch_rows(connection, "SELECT state FROM account_deletions") == [
        {"state": "erasing"}
    ]
    assert {"action": "account_deleted", "reason_code": "admin"} in await operator_actions(run_slot)


async def test_only_the_admin_deletes_accounts(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        user_id = await open_account(bench, EMAIL)
        refused = await bench.http.delete(f"/v1/admin/users/{user_id}")

    assert refused.status_code == 401
