"""The active data homes of a process (ADR 0086)."""

import pytest

from gorbusha.core.kernel.homes import Home, active_homes, effective_home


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
