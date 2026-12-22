"""Settings > Appearance over HTTP: defaults, partial changes, refusals, isolation, export."""

from typing import Any

from redis.asyncio import Redis

from gorbusha.features.identity.application.account_data import ERASED_TABLES, PERSON_ROWS
from gorbusha.features.identity.infrastructure.appearance_records import UserAppearance
from tests.features.identity.account_bench import AccountBench, account_bench, open_account
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

PASSWORD = "correct horse battery"
PATH = "/v1/me/appearance"


async def signed_in(bench: AccountBench, email: str) -> dict[str, str]:
    await open_account(bench, email, PASSWORD)
    answer = await bench.http.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert answer.status_code == 200, answer.text
    return {"Authorization": f"Bearer {answer.json()['access_token']}"}


def settings_of(body: dict[str, Any]) -> dict[str, Any]:
    """The settings without the bookkeeping fields."""
    return {key: value for key, value in body.items() if key not in {"revision", "updated_at"}}


DEFAULTS: dict[str, Any] = {
    "interface_font_size": 14,
    "code_font_size": 12,
    "reduced_motion": "system",
    "theme_mode": "light",
    "separate_themes": False,
    "light": {"palette": "default", "accent": "palette", "font": "geist"},
    "dark": {"palette": "default", "accent": "palette", "font": "geist"},
    "streamer_mode": False,
    "diff_markers": "color",
    "phone_tabs": {
        "supplier": ["dashboard", "products", "stores", "orders", "messages"],
        "store": ["dashboard", "products", "orders", "sales", "messages"],
        "admin": ["dashboard", "users", "ai-models", "support", "complaints"],
    },
}


async def test_a_new_person_reads_the_defaults_and_changes_some_fields(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    del run_slot
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        headers = await signed_in(bench, "look@example.com")
        first = (await bench.http.get(PATH, headers=headers)).json()
        changed = await bench.http.patch(
            PATH,
            headers=headers,
            json={"interface_font_size": 16, "streamer_mode": True, "dark": {"accent": "rose"}},
        )
        again = await bench.http.patch(PATH, headers=headers, json={"streamer_mode": True})
        reread = (await bench.http.get(PATH, headers=headers)).json()

    assert settings_of(first) == DEFAULTS
    assert (first["revision"], first["updated_at"]) == (0, None)
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["revision"] == 1
    assert settings_of(body) == DEFAULTS | {
        "interface_font_size": 16,
        "streamer_mode": True,
        "dark": {"palette": "default", "accent": "rose", "font": "geist"},
    }
    # Повтор того же значения ничего не пишет: ревизия прежняя.
    assert again.json()["revision"] == 1
    assert reread == body


async def test_a_value_outside_the_contract_is_refused_and_changes_nothing(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    del run_slot
    bodies: list[dict[str, Any]] = [
        {"interface_font_size": 11},
        {"interface_font_size": 21},
        {"code_font_size": 9},
        {"code_font_size": 21},
        {"interface_font_size": 14.5},
        {"reduced_motion": "sometimes"},
        {"diff_markers": "emoji"},
        {"theme_mode": "sepia"},
        {"light": {"font": "Comic Sans"}},
        {"dark": {"palette": "neon"}},
        {"light": {"shade": "grey"}},
        {"wallpaper": "cats"},
        {"phone_tabs": {"store": []}},
        {"phone_tabs": {"store": ["dashboard", "products", "orders", "sales", "mail", "kanban"]}},
        {"phone_tabs": {"supplier": ["suppliers"]}},
        {"phone_tabs": {"courier": ["dashboard"]}},
    ]
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        headers = await signed_in(bench, "strict@example.com")
        refusals = [await bench.http.patch(PATH, headers=headers, json=body) for body in bodies]
        after = (await bench.http.get(PATH, headers=headers)).json()
        anonymous = await bench.http.get(PATH)

    assert [answer.status_code for answer in refusals] == [422] * len(bodies)
    assert all(answer.json()["error"]["code"] == "validation_error" for answer in refusals)
    assert settings_of(after) == DEFAULTS
    assert after["revision"] == 0
    assert anonymous.status_code == 401


async def test_each_person_sees_only_their_own_settings(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    del run_slot
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        anna = await signed_in(bench, "anna@example.com")
        boris = await signed_in(bench, "boris@example.com")
        await bench.http.patch(PATH, headers=anna, json={"streamer_mode": True})
        await bench.http.patch(PATH, headers=boris, json={"code_font_size": 18})
        annas = (await bench.http.get(PATH, headers=anna)).json()
        boriss = (await bench.http.get(PATH, headers=boris)).json()

    assert settings_of(annas) == DEFAULTS | {"streamer_mode": True}
    assert settings_of(boriss) == DEFAULTS | {"code_font_size": 18}


async def test_a_bottom_bar_is_kept_in_the_order_chosen_and_others_stay(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    del run_slot
    chosen = ["sales", "my-products", "dashboard"]
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        headers = await signed_in(bench, "bar@example.com")
        changed = await bench.http.patch(
            PATH, headers=headers, json={"phone_tabs": {"store": chosen}}
        )
        repeated = await bench.http.patch(
            PATH, headers=headers, json={"phone_tabs": {"store": ["sales", "sales"]}}
        )
        reread = (await bench.http.get(PATH, headers=headers)).json()

    assert changed.status_code == 200, changed.text
    assert changed.json()["phone_tabs"] == DEFAULTS["phone_tabs"] | {"store": chosen}
    assert repeated.status_code == 422
    assert repeated.json()["error"]["code"] == "phone_tabs_malformed"
    assert reread == changed.json()


async def test_restoring_the_defaults_moves_the_revision_forward(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        headers = await signed_in(bench, "reset@example.com")
        await bench.http.patch(PATH, headers=headers, json={"separate_themes": True})
        await bench.http.patch(PATH, headers=headers, json={"diff_markers": "signs"})
        restored = await bench.http.delete(PATH, headers=headers)

    assert restored.status_code == 200, restored.text
    assert settings_of(restored.json()) == DEFAULTS
    assert restored.json()["revision"] == 3
    rows = await fetch_rows(
        run_slot.claimed.connection, "SELECT revision, separate_themes FROM user_appearance"
    )
    assert [dict(row) for row in rows] == [{"revision": 3, "separate_themes": False}]


def test_the_export_and_the_erasure_cover_the_settings() -> None:
    assert "user_appearance" in {rows.table.name for rows in PERSON_ROWS}
    assert UserAppearance in ERASED_TABLES
