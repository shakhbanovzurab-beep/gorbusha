"""The admin's search, the card and the account actions (identity steps 8b and 12a, ADR 0049)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
from redis.asyncio import Redis

from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.channels.subscriptions import audit_operator_action
from gorbusha.features.identity.contracts import OperatorActed, OperatorAction
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    SupplierProfile,
)
from tests.features.identity.account_bench import AccountBench, account_bench
from tests.features.identity.admin_bench import sign_in_admin
from tests.features.identity.test_deletion import events
from tests.features.identity.test_profile import bearer
from tests.features.identity.test_sign_in import PASSWORD, account
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

RUSSIAN = "ivan.petrov@example.com"
EUROPEAN = "ivan.sidorov@example.com"


async def named(run_slot: RunSlot, user_id: UUID, name: str) -> None:
    await run_slot.claimed.connection.execute(
        "UPDATE users SET full_name = %s WHERE id = %s", (name, user_id)
    )


async def sign_in(bench: AccountBench, email: str) -> httpx.Response:
    return await bench.http.post("/v1/auth/login", json={"email": email, "password": PASSWORD})


async def test_search_finds_by_email_and_pages_by_name(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        russian = await account(bench, run_slot, email=RUSSIAN)
        european = await account(bench, run_slot, email=EUROPEAN)
        await named(run_slot, russian, "Ivan Petrov")
        await named(run_slot, european, "Ivan Sidorov")
        await sign_in_admin(bench.http)

        async def search(**params: str | int | None) -> httpx.Response:
            return await bench.http.get("/v1/admin/users", params=params)

        by_email = (await search(email=EUROPEAN.upper())).json()
        first = (await search(name="IVAN", limit=1)).json()
        second = (await search(name="ivan", limit=1, cursor=first["next_cursor"])).json()
        directory = (await search(limit=10)).json()
        unknown = (await search(email="nobody@example.com")).json()
        wildcard = (await search(name="%_")).json()
        refused = await search(email=RUSSIAN, name="ivan")

    assert [item["id"] for item in by_email["items"]] == [str(european)]
    assert [item["id"] for item in first["items"]] == [str(european)]
    assert [item["id"] for item in second["items"]] == [str(russian)]
    assert second["next_cursor"] is None
    assert {item["id"] for item in directory["items"]} == {str(russian), str(european)}
    assert (unknown["items"], wildcard["items"]) == ([], [])
    assert (refused.status_code, refused.json()["error"]["code"]) == (
        422,
        "search_filters_conflict",
    )


async def test_block_and_unblock_end_sessions_at_once_and_leave_one_audit_event_each(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        target = await account(bench, run_slot, email=RUSSIAN)
        await sign_in_admin(bench.http)
        live = bearer((await sign_in(bench, RUSSIAN)).json()["access_token"])
        reason = {"reason_code": "abuse"}

        async def act(action: str) -> httpx.Response:
            return await bench.http.post(f"/v1/admin/users/{target}/{action}", json=reason)

        blocked = await act("block")
        refused_live = await bench.http.get("/v1/auth/me", headers=live)
        refused_sign_in = await sign_in(bench, RUSSIAN)
        again = await act("block")
        unblocked = await act("unblock")
        back = await sign_in(bench, RUSSIAN)
        ban = await bench.http.post(f"/v1/admin/users/{target}/ban", json=reason)
        card = (await bench.http.get(f"/v1/admin/users/{target}")).json()

    assert blocked.json()["user"]["state"] == "frozen"
    assert (refused_live.status_code, refused_live.json()["detail"]) == (403, "account_frozen")
    assert refused_sign_in.json()["detail"] == "account_frozen"
    assert (again.status_code, back.status_code) == (200, 200)
    assert unblocked.json()["user"]["state"] == "active"
    assert ban.status_code in {404, 405}
    assert "operator_roles" not in card
    assert len(card["sessions"]) == 1
    assert card["spend"] == {"today_usd": "0", "week_usd": "0", "month_usd": "0"}
    names = await events(run_slot)
    # Открытие аккаунта, блокировка и разблокировка.
    assert names.count("identity.operator.acted") == 3
    assert names.count("identity.account.blocked") == 1
    assert names.count("identity.account.unblocked") == 1


async def test_an_account_banned_before_stays_closed(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        target = await account(bench, run_slot, email=RUSSIAN)
        await run_slot.claimed.connection.execute(
            "UPDATE users SET state = 'banned' WHERE id = %s", (target,)
        )
        await sign_in_admin(bench.http)
        unblocked = await bench.http.post(
            f"/v1/admin/users/{target}/unblock", json={"reason_code": "appeal"}
        )

    assert (unblocked.status_code, unblocked.json()["error"]["code"]) == (
        409, "account_state_conflict",
    )  # fmt: skip


async def test_the_directory_follows_a_block_and_the_audit_names_no_operator(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        target = await account(bench, run_slot)
    event = OperatorActed(
        target_user_id=target, action=OperatorAction.ACCOUNT_BLOCKED,
        reason_code="abuse",
    )  # fmt: skip
    received = ReceivedEvent(event, new_id(), 1, datetime.now(UTC), TenancyScope(target))
    async with db.transactions.begin(TenancyScope()) as session:
        await audit_operator_action(session, received)

    eu = run_slot.claimed.connection
    [entry] = await fetch_rows(eu, "SELECT state FROM directory_entries")
    [audit] = await fetch_rows(eu, "SELECT operator_id FROM operator_audit_events")
    assert (entry["state"], audit["operator_id"]) == ("frozen", None)


async def test_the_admin_row_and_card_name_the_persons_primary_account(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        target = await account(bench, run_slot, email=RUSSIAN)
        org = uuid4()
        async with db.transactions.begin(TenancyScope(target, org)) as session:
            session.add(
                Organization(
                    id=org,
                    slug=f"romashka-{org.hex[:8]}",
                    name="Romashka",
                    legal_name="Romashka LLC",
                    city="Москва",
                    kind="supplier",
                    created_by=target,
                )
            )
            await session.flush()
            session.add(
                Membership(
                    id=uuid4(),
                    org_id=org,
                    user_id=target,
                    role="owner",
                    job_title="head",
                )
            )
            session.add(SupplierProfile(org_id=org, description="Электроника"))
        await sign_in_admin(bench.http)

        row = (await bench.http.get("/v1/admin/users", params={"email": RUSSIAN})).json()["items"][
            0
        ]
        card = (await bench.http.get(f"/v1/admin/users/{target}")).json()

    assert (row["account_kind"], row["account_status"]) == ("supplier", "active")
    assert (row["company"], row["company_id"], row["city"]) == (
        "Romashka",
        str(org),
        "Москва",
    )
    assert row["account_detail"] == "Электроника"
    assert card["user"]["company_id"] == str(org)
    assert card["user"]["account_detail"] == "Электроника"
