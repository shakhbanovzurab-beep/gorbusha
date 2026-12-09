"""Data homes: where the data of an account or a company lives (target architecture §4.1, §6)."""

import os
from collections.abc import Mapping
from enum import StrEnum

# Production of Gorbusha has one physical data home: EU. The enum keeps the historical
# "ru" member so old tokens, task payloads and migration history remain readable while
# the cutover command moves their data; runtime loops use `active_homes()` and therefore
# never open a database or bucket that is not configured.
# Set by `GORBUSHA_ACTIVE_HOMES`, for example `eu` on the single-home production plane.
# With no value every home stays active: local development and the two-home test harness.


class Home(StrEnum):
    """A data home identifier, kept compatible with historical tokens and migrations.

    Production has one physical home, the EU (ADR 0090): one PostgreSQL cluster and one
    S3 bucket. The historical `ru` value remains readable so old tokens and task payloads
    become the effective EU home instead of breaking. `active_homes()` is the only list
    runtime code may open; `Home` itself is not an iteration source any more.
    """

    RU = "ru"
    EU = "eu"


DEFAULT_ACTIVE_HOMES = (Home.RU, Home.EU)


def active_homes(environ: Mapping[str, str] | None = None) -> tuple[Home, ...]:
    """The homes this process may open, in configuration order.

    Production has one physical home (`eu`); the two-home default keeps local development
    and the existing test harness working. `load_settings` passes its own environment, so
    a test or a command never depends on the process environment by accident.
    """
    raw = (os.environ if environ is None else environ).get("GORBUSHA_ACTIVE_HOMES", "").strip()
    if not raw:
        return DEFAULT_ACTIVE_HOMES
    values = [part.lower() for part in raw.replace(",", " ").split() if part]
    if not values:
        raise ValueError("GORBUSHA_ACTIVE_HOMES: expected at least one of ru, eu")
    try:
        chosen = tuple(dict.fromkeys(Home(value) for value in values))
    except ValueError as error:
        raise ValueError("GORBUSHA_ACTIVE_HOMES: expected ru and/or eu") from error
    return chosen


def effective_home(home: Home, environ: Mapping[str, str] | None = None) -> Home:
    """The enabled home that owns `home`'s data after a single-home cutover."""
    enabled = active_homes(environ)
    return home if home in enabled else enabled[0]
