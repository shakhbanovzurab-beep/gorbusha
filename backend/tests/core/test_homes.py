"""The active data homes of a process (ADR 0090)."""

from types import SimpleNamespace
from typing import cast
from uuid import UUID

import pytest

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home, active_homes, effective_home
from gorbusha.features.identity.application.social import SocialServices, SocialSignIn
from gorbusha.features.identity.domain.social import SocialIdentity
from gorbusha.features.notes.application.shared_links import SharedLinks


def test_the_default_keeps_the_two_home_development_topology(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GORBUSHA_ACTIVE_HOMES", raising=False)

    assert active_homes() == (Home.RU, Home.EU)
    assert effective_home(Home.RU) is Home.RU


def test_the_production_cutover_exposes_only_the_eu_home(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GORBUSHA_ACTIVE_HOMES", "eu")

    assert active_homes() == (Home.EU,)
    assert effective_home(Home.RU) is Home.EU
    assert effective_home(Home.EU) is Home.EU


def test_an_unknown_home_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GORBUSHA_ACTIVE_HOMES", "eu,us")

    with pytest.raises(ValueError, match="ru and/or eu"):
        active_homes()


async def test_social_linking_reads_the_one_active_home(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = UUID("01a212d9-714b-72a6-a6ec-24aad7b25aa3")
    service = SocialSignIn(cast("SocialServices", SimpleNamespace()))
    seen: list[Home] = []

    async def link_in(home: Home, identity: object) -> UUID | None:
        del identity
        return user_id if home is Home.EU else None

    async def ensure_open(home: Home, found: UUID) -> None:
        assert found == user_id
        seen.append(home)

    async def touch(home: Home, found: UUID, identity: object) -> None:
        del identity
        assert found == user_id
        seen.append(home)

    monkeypatch.setattr(service, "_link_in", link_in)
    monkeypatch.setattr(service, "_ensure_open", ensure_open)
    monkeypatch.setattr(service, "_touch", touch)
    monkeypatch.setenv("GORBUSHA_ACTIVE_HOMES", "eu")

    assert await service._linked(cast("SocialIdentity", SimpleNamespace())) == (
        user_id,
        Home.EU,
    )
    assert seen == [Home.EU, Home.EU]


async def test_a_share_link_reads_the_one_active_home(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    meeting_id = UUID("01a212d9-714b-72a6-a6ec-24aad7b25aa3")
    org_id = UUID("01a212d9-719f-7525-bfa2-764b44c2bf21")
    service = SharedLinks(cast("HomeTransactions", SimpleNamespace()))

    async def lookup(home: Home, token: str) -> tuple[UUID, UUID | None] | None:
        del token
        return (meeting_id, org_id) if home is Home.EU else None

    monkeypatch.setattr(service, "_lookup", lookup)
    monkeypatch.setenv("GORBUSHA_ACTIVE_HOMES", "eu")

    assert await service.resolve("x" * 43) == (Home.EU, meeting_id, org_id)
