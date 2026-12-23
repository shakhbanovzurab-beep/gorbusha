"""Every public route answers a stranger with 401 unless it is listed as open (§11).

The check calls the composed apps, not their documentation: a route added without its
sign-in dependency answers something else and fails here until it is either protected or
deliberately listed in `OPEN_ROUTES`.
"""

import re
from collections.abc import Mapping, Sequence
from uuid import UUID

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

from gorbusha.composition.features import FEATURES
from tests.composition.public_routes import route_snapshot
from tests.composition.test_public_routes import compose
from tests.harness.run_slot import RunSlot
from tests.harness.settings import HarnessSettings

PARAMETER = re.compile(r"\{[^}]+\}")
SOME_ID = str(UUID(int=7))
# Вход, обновление и выход: сами проверяют пароль, код или токен из тела и cookie.
SIGN_IN = {
    "POST /v1/auth/login",
    "POST /v1/auth/logout",
    "POST /v1/auth/desktop/exchange",
    "POST /v1/auth/desktop/refresh",
    "POST /v1/admin/session",
    "DELETE /v1/admin/session",
}
# Возврат от провайдера OAuth: доступ даёт одноразовый state, без него — обратно в кабинет.
OAUTH_RETURNS = {
    "GET /v1/connectors/oauth/{provider}/callback",
    "GET /v1/integrations/oauth/attio/callback",
    "GET /v1/integrations/oauth/google/callback",
    "GET /v1/integrations/oauth/hubspot/callback",
    "GET /v1/integrations/oauth/microsoft/callback",
    "GET /v1/integrations/oauth/notion/callback",
    "GET /v1/integrations/oauth/slack/callback",
    "GET /v1/jira/oauth/callback",
}
# Публичные ссылки: доступ даёт случайный токен в адресе.
LINKS = {
    "GET /v1/files/share/{token}",
    "POST /v1/files/share/{token}/download",
    "GET /v1/invoices/{token}",
    "GET /v1/shared/{token}",
    "GET /v1/shared/{token}/comments",
    "POST /v1/shared/{token}/comments",
    "GET /v1/unsubscribe",
    "POST /v1/unsubscribe",
}
# Гости встреч: после разбора тела нужен пропуск комнаты X-Room-Pass, вход по ссылке его даёт.
MEETING_GUESTS = {
    "POST /v1/meetings/join/{token}",
    "POST /v1/meetings/live/{token}/join",
    "POST /v1/meetings/live/{token}/knock",
    "POST /v1/meetings/live/{token}/chat",
    "PUT /v1/meetings/live/{token}/hand",
    "POST /v1/meetings/live/{token}/hands/{principal}",
    "POST /v1/meetings/live/{token}/admissions/{knock_id}",
    "PATCH /v1/meetings/live/{token}/members/{principal}",
    "POST /v1/meetings/rooms/{room_id}/chat",
    "PUT /v1/meetings/rooms/{room_id}/board",
    "POST /v1/meetings/rooms/{room_id}/board/picture",
}
# Секрет вебхука проверяется после разбора тела; картинки писем и готовность — для всех.
OTHER = {
    "POST /v1/telegram/webhook/{account}",
    "GET /email/{name}",
    "GET /v1/health",
}
OPEN_ROUTES = frozenset(SIGN_IN | OAUTH_RETURNS | LINKS | MEETING_GUESTS | OTHER)


async def answers(app: FastAPI, routes: Sequence[str]) -> Mapping[str, int]:
    """What the app answers a caller without a cookie, a key or a signature, by route."""
    found: dict[str, int] = {}
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="https://testserver") as client:
        for route in routes:
            method, path = route.split(" ", 1)
            if method == "WS":
                continue
            async with client.stream(method, PARAMETER.sub(SOME_ID, path)) as response:
                found[route] = response.status_code
    return found


async def test_a_stranger_gets_nothing_but_the_open_routes(
    run_slot: RunSlot, harness_settings: HarnessSettings, valkey: Redis
) -> None:
    # Ограничители частоты считают и чужие запросы: фикстура уберёт их счётчики.
    del valkey
    async with compose(run_slot, harness_settings, FEATURES) as apps:
        got: dict[str, int] = {}
        for app in apps.values():
            got |= await answers(app, route_snapshot(app))
    assert {route for route, status in got.items() if status != 401} == OPEN_ROUTES
