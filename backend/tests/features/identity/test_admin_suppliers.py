"""The operator's supplier creation: login, password, active account (ADR 0085)."""

from redis.asyncio import Redis

from tests.features.identity.admin_bench import sign_in_admin
from tests.features.identity.registration_bench import BenchOptions, registration_bench
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

EMAIL = "operator.supplier@example.com"
PASSWORD = "a supplier password"


async def test_the_operator_creates_a_supplier_that_can_sign_in(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(
        db.transactions, valkey, redis_cache, BenchOptions(create_account=True)
    ) as bench:
        await sign_in_admin(bench.http)
        created = await bench.http.post(
            "/v1/admin/suppliers",
            json={
                "email": EMAIL,
                "password": PASSWORD,
                "full_name": "Иван Петров",
                "company_name": "ТехноСнаб",
            },
        )
        login = await bench.http.post("/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})

    assert created.status_code == 201, created.text
    assert login.status_code == 200, login.text
    organizations = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT kind, status, name FROM organizations",
    )
    users = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT email, state, email_verified_at IS NOT NULL AS verified FROM users",
    )
    profiles = await fetch_rows(
        run_slot.claimed.connection, "SELECT count(*) AS count FROM supplier_profiles"
    )
    assert organizations == [{"kind": "supplier", "status": "active", "name": "ТехноСнаб"}]
    assert users == [{"email": EMAIL, "state": "active", "verified": True}]
    assert profiles == [{"count": 1}]
