"""Public share links: optional passwords, the public card and the signed download."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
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
    who = person(Home.RU, uuid.uuid4())
    file = await file_bench.file(who, "Plan.pdf", BODY)

    link = await file_bench.shares.create(who, file.id, None)
    token = token_of(link.url)
    card = await file_bench.shares.public(Home.RU, token)
    download = await file_bench.shares.download(Home.RU, token, None)

    assert (link.url, link.short_url, link.password_required) == (
        f"{SHARE_BASE}/app/share/ru/{token}",
        None,
        False,
    )
    assert (card.name, card.size_bytes, card.password_required) == ("Plan.pdf", len(BODY), False)
    assert download.url.startswith(f"{EDGE}/ru/")


async def test_a_password_protects_the_share_and_its_bytes(file_bench: FileBench) -> None:
    who = person(Home.EU, uuid.uuid4())
    file = await file_bench.file(who, "Budget.pdf", BODY)
    link = await file_bench.shares.create(who, file.id, "correct horse")
    token = token_of(link.url)

    assert link.password_required
    assert (await file_bench.shares.public(Home.EU, token)).password_required
    with pytest.raises(AppError, match="share_password_required"):
        await file_bench.shares.download(Home.EU, token, None)
    with pytest.raises(AppError, match="share_password_invalid"):
        await file_bench.shares.download(Home.EU, token, "wrong")
    assert (await file_bench.shares.download(Home.EU, token, "correct horse")).url.startswith(
        f"{EDGE}/eu/"
    )


async def test_a_deleted_file_closes_its_share(file_bench: FileBench) -> None:
    who = person(Home.RU, uuid.uuid4())
    file = await file_bench.file(who, "Old.pdf", BODY)
    token = token_of((await file_bench.shares.create(who, file.id, None)).url)

    await file_bench.manager.delete(who, file.id)

    with pytest.raises(AppError, match="share_not_found"):
        await file_bench.shares.public(Home.RU, token)


async def test_the_shortener_is_used_when_it_answers(file_bench: FileBench) -> None:
    who = person(Home.RU, uuid.uuid4())
    file = await file_bench.file(who, "Short.pdf", BODY)
    shares = Shares(
        file_bench.uploads.transactions,
        (file_bench.uploads.storage.objects, EDGE),
        SHARE_BASE,
        TestShortener(),
    )

    assert (await shares.create(who, file.id, None)).short_url == "https://clck.ru/test"


async def test_the_share_routes_answer_the_cabinet_and_the_public(file_bench: FileBench) -> None:
    who = person(Home.RU, uuid.uuid4())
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
    headers = {"Authorization": f"Bearer person:{who.user_id}:{Home.RU.value}"}

    async with client_of(app) as http:
        made = await http.post(
            f"/v1/files/{file.id}/share", json={"password": "secret"}, headers=headers
        )
        token = token_of(made.json()["url"])
        card = await http.get(f"/v1/files/share/ru/{token}")
        missing = await http.post(f"/v1/files/share/ru/{token}/download", json={})
        opened = await http.post(
            f"/v1/files/share/ru/{token}/download", json={"password": "secret"}
        )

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
    assert (opened.status_code, opened.json()["url"].startswith(f"{EDGE}/ru/")) == (200, True)
