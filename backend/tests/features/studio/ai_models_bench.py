"""The admin's AI models screen over the slot: its routes, a stand-in admin session, scripted
OpenRouter answers for the model list and for the management key (studio plan §3.5)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from cryptography.fernet import Fernet
from pydantic import SecretStr

from gorbusha.core.ai.keys import ProviderKeyStore
from gorbusha.core.ai.spend.reports import SpendReports
from gorbusha.core.ai.spend.standing import Credits, OpenRouterCredits, openrouter_key_accepted
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ADMIN_COOKIE, ADMIN_GATE
from gorbusha.features.studio.application.ai_models_screen import AiModelsScreen
from gorbusha.features.studio.channels.http.admin_ai_models import build_admin_ai_models_router
from gorbusha.features.studio.channels.http.admin_openrouter import build_admin_openrouter_router
from tests.core.web.probe_app import build_probe_app, client_of
from tests.doubles.business_calendar import MOSCOW
from tests.doubles.openrouter import ScriptedOpenRouter
from tests.features.billing.catalogue_bench import ADMIN_SESSION, BenchGate
from tests.features.studio.catalogue_bench import catalogue_bench
from tests.harness.database_access import DatabaseAccess

FLASH, SCRIBE = "google/gemini-3.8-flash", "elevenlabs/scribe-v2"
# Расходы пишутся в этот миг, и экран считает «сегодня» и месяц от него же: иначе прогон
# через полночь по Москве (21:00 UTC) кладёт строки во вчерашний день экрана.
NOW = datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class ScreenBench:
    """The admin's client, an anonymous one, and the scripted OpenRouter of the bench."""

    admin: httpx.AsyncClient
    anonymous: httpx.AsyncClient
    openrouter: ScriptedOpenRouter
    management: ScriptedOpenRouter


@asynccontextmanager
async def screen_bench(db: DatabaseAccess) -> AsyncIterator[ScreenBench]:
    """The routes over the slot, with a stand-in admin session and a management key."""
    bench = catalogue_bench(db)
    management = ScriptedOpenRouter()
    reports = SpendReports(db.transactions, MOSCOW)
    fallback = SecretStr("sk-or-v1-0123456789abcdef9f2c")
    ring = FernetKeyRing(SecretStr(Fernet.generate_key().decode()))
    keys = ProviderKeyStore(db.transactions, ring, fallback)

    async def credits(token: str, *, fresh: bool) -> Credits | None:
        del token
        return await OpenRouterCredits(management.client()).credits(fresh=fresh)

    async def verify(token: str) -> bool | None:
        del token
        return await openrouter_key_accepted(management.client())

    view = AiModelsScreen(
        db.transactions,
        (reports, bench.listing),
        keys,
        credits,
        clock=lambda: NOW,
        verify=verify,
    )
    ports = PortDirectory()
    ports.install([ADMIN_GATE.bind(BenchGate())])
    app = build_probe_app(
        extra=(
            build_admin_ai_models_router((bench.admin, view), ports),
            build_admin_openrouter_router(view, ports),
        )
    ).app
    async with client_of(app) as admin, client_of(app) as anonymous:
        admin.cookies.set(ADMIN_COOKIE, ADMIN_SESSION)
        yield ScreenBench(admin, anonymous, bench.openrouter, management)
