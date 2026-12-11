"""The authenticator: draft tokens, Valkey outages and the captcha on every sign-in."""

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
from tests.features.identity.account_bench import (
    BenchOptions,
    OnlyOk,
    account_bench,
    open_account,
)
from tests.features.identity.test_sign_in import EMAIL, PASSWORD, account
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
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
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


async def test_every_sign_in_of_every_client_needs_the_captcha_before_the_password(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(
        db.transactions, valkey, redis_cache, BenchOptions(captcha=OnlyOk())
    ) as bench:
        await open_account(bench, EMAIL, PASSWORD)
        right = {"email": EMAIL, "password": PASSWORD}
        missing = await bench.http.post("/v1/auth/login", json=right)
        invalid = await bench.http.post("/v1/auth/login", json={**right, "captcha_token": "no"})
        desktop = await bench.http.post(
            "/v1/auth/login", json=right, headers={"X-Client-Kind": "desktop"}
        )
        wrong_password = await bench.http.post(
            "/v1/auth/login", json={"email": EMAIL, "password": "nope"}
        )
        solved = await bench.http.post("/v1/auth/login", json={**right, "captcha_token": "ok"})

    refusals = [missing, invalid, desktop, wrong_password]
    assert [(answer.status_code, answer.json()["detail"]) for answer in refusals] == [
        (400, "captcha_failed")
    ] * 4
    assert solved.status_code == 200
