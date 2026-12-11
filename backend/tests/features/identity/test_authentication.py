"""The authenticator: draft tokens, Valkey outages and the captcha after failures (step 3a)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.identity.application.authentication import TokenAuthenticator
from gorbusha.features.identity.domain.tokens import AccessClaims
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.token_codec import TokenCodec
from gorbusha.features.identity.settings import TokenKey
from tests.features.identity.registration_bench import (
    BenchOptions,
    RegistrationBench,
    form,
    mailed_codes,
    registration_bench,
)
from tests.features.identity.test_sign_in import EMAIL, PASSWORD, account
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

DRAFT_SECRET = "draft-secret-of-the-identity-tests-32b"
KEYS = (
    TokenKey("k1", SecretStr("signing-key-of-the-identity-tests-32b")),
    TokenKey("d", SecretStr(DRAFT_SECRET)),
)


def authenticator(db: DatabaseAccess, cache: Redis, valkey: Redis) -> TokenAuthenticator:
    del db, cache
    return TokenAuthenticator(TokenCodec(KEYS), AccountMarkers(valkey))


def access_token(issued: timedelta = timedelta(0)) -> str:
    now = datetime.now(UTC) - issued
    claims = AccessClaims(new_id(), 0, now, now + timedelta(minutes=30))
    return TokenCodec(KEYS).encode_access(claims)


async def test_without_valkey_a_request_passes_on_its_signature(
    db: DatabaseAccess, redis_cache: Redis
) -> None:
    silent = Redis.from_url("redis://127.0.0.1:9/0", socket_connect_timeout=0.05)
    try:
        principal = await authenticator(db, redis_cache, silent).principal(access_token())
    finally:
        await silent.aclose()

    assert principal.token_version == 0


async def test_a_draft_token_signs_its_person_in(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(db.transactions, valkey, redis_cache) as bench:
        user_id = await account(bench, run_slot)
    now = int(datetime.now(UTC).timestamp())
    payload = {"sub": str(user_id), "typ": "access", "tv": 0, "iat": now, "exp": now + 600}
    draft = jwt.encode(payload, DRAFT_SECRET, algorithm="HS256")

    principal = await authenticator(db, redis_cache, valkey).principal(draft)

    assert principal.user_id == user_id


@pytest.mark.parametrize(
    ("token", "detail"),
    [
        (access_token(issued=timedelta(hours=1)), "Token expired"),
        ("not-a-token", "Invalid token"),
    ],
)
async def test_a_bad_token_answers_the_drafts_detail(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis, token: str, detail: str
) -> None:
    with pytest.raises(AppError) as raised:
        await authenticator(db, redis_cache, valkey).principal(token)

    assert (raised.value.status, raised.value.detail) == (401, detail)


class OnlyOk:
    """A captcha that passes the token `ok` alone."""

    async def passed(self, token: str | None, remote_address: str) -> bool:
        del remote_address
        return token == "ok"


async def test_three_failures_bring_the_captcha_for_every_client(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(
        db.transactions, valkey, redis_cache, BenchOptions(captcha=OnlyOk())
    ) as bench:
        registration = {**form(EMAIL), "captcha_token": "ok"}
        await bench.http.post("/v1/auth/register", json=registration)
        await account_from_pending(bench, run_slot)
        wrong = {"email": EMAIL, "password": "nope"}
        failures = [await bench.http.post("/v1/auth/login", json=wrong) for _ in range(3)]
        desktop = await bench.http.post(
            "/v1/auth/login",
            json={"email": EMAIL, "password": PASSWORD},
            headers={"X-Client-Kind": "desktop"},
        )
        solved = await bench.http.post(
            "/v1/auth/login", json={"email": EMAIL, "password": PASSWORD, "captcha_token": "ok"}
        )

    assert [answer.status_code for answer in failures] == [401, 401, 401]
    assert (desktop.status_code, desktop.json()["detail"]) == (400, "captcha_failed")
    assert solved.status_code == 200


async def account_from_pending(bench: RegistrationBench, run_slot: RunSlot) -> None:
    """Confirm the registration the test started (its code is the last one mailed)."""
    [pending] = await fetch_rows(
        run_slot.claimed.connection, "SELECT id FROM pending_registrations"
    )
    code = (await mailed_codes(run_slot, bench.key_ring))[-1]
    answer = await bench.http.post(
        "/v1/auth/register/verify", json={"registration_id": str(pending["id"]), "code": code}
    )
    assert answer.status_code == 201
    bench.http.cookies.clear()
