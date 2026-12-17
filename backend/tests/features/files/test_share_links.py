"""Public share links: optional passwords, the public card and the signed download."""

import uuid

import pytest
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.features.files.application.shares import Shares
from gorbusha.features.files.channels.http.files import build_files_router
from gorbusha.features.files.channels.http.shares import build_shares_router
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.files.file_bench import EDGE, SHARE_BASE, FileBench
from tests.features.files.upload_bench import person

BODY = b"%PDF shared report" * 20


class TestShortener:
    """A shortener the test controls."""

    async def shorten(self, url: str) -> str | None:
        del url
        return "https://clck.ru/test"


def token_of(url: str) -> str:
    return url.rsplit("/", 1)[-1]


async def test_a_share_without_a_password_opens_the_file(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    file = await file_bench.file(who, "Plan.pdf", BODY)

    link = await file_bench.shares.create(who, file.id, None)
    token = token_of(link.url)
    card = await file_bench.shares.public(token)
    download = await file_bench.shares.download(token, None)

    assert (link.url, link.short_url, link.password_required) == (
        f"{SHARE_BASE}/app/share/{token}",
        None,
        False,
    )
    assert (card.name, card.size_bytes, card.password_required) == ("Plan.pdf", len(BODY), False)
    assert download.url.startswith(f"{EDGE}/")


async def test_a_password_protects_the_share_and_its_bytes(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    file = await file_bench.file(who, "Budget.pdf", BODY)
    link = await file_bench.shares.create(who, file.id, "correct horse")
    token = token_of(link.url)

    assert link.password_required
    assert (await file_bench.shares.public(token)).password_required
    with pytest.raises(AppError, match="share_password_required"):
        await file_bench.shares.download(token, None)
    with pytest.raises(AppError, match="share_password_invalid"):
        await file_bench.shares.download(token, "wrong")
    assert (await file_bench.shares.download(token, "correct horse")).url.startswith(f"{EDGE}/")


async def test_a_deleted_file_closes_its_share(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    file = await file_bench.file(who, "Old.pdf", BODY)
    token = token_of((await file_bench.shares.create(who, file.id, None)).url)

    await file_bench.manager.delete(who, file.id)

    with pytest.raises(AppError, match="share_not_found"):
        await file_bench.shares.public(token)


async def test_the_shortener_is_used_when_it_answers(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    file = await file_bench.file(who, "Short.pdf", BODY)
    shares = Shares(
        file_bench.uploads.transactions,
        (file_bench.uploads.storage.objects, EDGE),
        SHARE_BASE,
        TestShortener(),
    )

    assert (await shares.create(who, file.id, None)).short_url == "https://clck.ru/test"


async def test_share_downloads_are_rate_limited_per_address_and_token(
    file_bench: FileBench, valkey: Redis
) -> None:
    who = person(uuid.uuid4())
    file = await file_bench.file(who, "Guarded.pdf", BODY)
    token = token_of((await file_bench.shares.create(who, file.id, None)).url)
    limiter = RateLimiter(valkey, KeyValueMetrics(CollectorRegistry()))
    app = build_probe_app(
        extra=(
            build_shares_router(file_bench.shares, file_bench.ports, limiter),
            build_files_router(
                (file_bench.manager, file_bench.downloads, file_bench.transfers),
                file_bench.ports,
            ),
        )
    ).app

    async with client_of(app) as http:
        answers = [await http.post(f"/v1/files/share/{token}/download", json={}) for _ in range(11)]

    assert [response.status_code for response in answers[:10]] == [200] * 10
    assert answers[10].status_code == 429
    assert answers[10].json()["error"]["code"] == "rate_limited"
    assert "retry-after" in answers[10].headers


async def test_the_share_routes_answer_the_cabinet_and_the_public(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    file = await file_bench.file(who, "Shared.pdf", BODY)
    app = build_probe_app(
        extra=(
            build_shares_router(file_bench.shares, file_bench.ports),
            build_files_router(
                (file_bench.manager, file_bench.downloads, file_bench.transfers),
                file_bench.ports,
            ),
        )
    ).app
    headers = {"Authorization": f"Bearer person:{who.user_id}"}

    async with client_of(app) as http:
        made = await http.post(
            f"/v1/files/{file.id}/share", json={"password": "secret12"}, headers=headers
        )
        token = token_of(made.json()["url"])
        card = await http.get(f"/v1/files/share/{token}")
        missing = await http.post(f"/v1/files/share/{token}/download", json={})
        opened = await http.post(f"/v1/files/share/{token}/download", json={"password": "secret12"})

    assert (made.status_code, made.json()["password_required"]) == (201, True)
    assert (card.status_code, card.json()["name"], card.json()["password_required"]) == (
        200,
        "Shared.pdf",
        True,
    )
    assert (missing.status_code, missing.json()["error"]["code"]) == (
        403,
        "share_password_required",
    )
    assert (opened.status_code, opened.json()["url"].startswith(f"{EDGE}/")) == (200, True)
