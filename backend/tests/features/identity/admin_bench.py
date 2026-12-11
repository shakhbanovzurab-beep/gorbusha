"""The admin's routes over the identity bench: the session and accounts."""

from uuid import UUID

import httpx
from fastapi import APIRouter
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.ai.spend.reports import SpendReports
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.application.account_states import AccountStates
from gorbusha.features.identity.application.admin_access import AdminAccess, AdminCredentials
from gorbusha.features.identity.application.admin_accounts import AdminAccounts
from gorbusha.features.identity.application.admin_deletion import AdminDeletions
from gorbusha.features.identity.application.admin_users import AdminUsers
from gorbusha.features.identity.application.passwords import Passwords
from gorbusha.features.identity.channels.http.admin_accounts import build_admin_accounts_router
from gorbusha.features.identity.channels.http.admin_session import build_admin_session_router
from gorbusha.features.identity.channels.http.admin_users import build_admin_users_router
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.admin_sessions import AdminSessions
from gorbusha.features.identity.infrastructure.captcha import Captcha
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from tests.doubles.business_calendar import MOSCOW
from tests.features.identity.bench_keys import COOKIES, SIGNING_KEYS

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "a long admin passphrase"
# Токен, который пропускают капчи стендов: CaptchaOff — любой, OnlyOk — только этот.
PASSED_CAPTCHA = "ok"


async def admin_access(
    valkey: Redis, hasher: PasswordHasher, guards: tuple[RateLimiter, Captcha]
) -> AdminAccess:
    """The admin of the bench, with its password hashed at the bench's cost."""
    credentials = AdminCredentials(ADMIN_USERNAME, SecretStr(await hasher.hash(ADMIN_PASSWORD)))
    signing = SIGNING_KEYS[0].secret.get_secret_value().encode()
    return AdminAccess(credentials, hasher, AdminSessions(valkey, signing), guards)


def admin_routers(
    transactions: Transactions,
    directory: tuple[Directory, bytes],
    events: tuple[AccountMarkers, EventOutbox, list[UUID]],
    access: tuple[AdminAccess, RateLimiter, PortDirectory, PasswordHasher],
    passwords: Passwords,
) -> tuple[APIRouter, ...]:
    """`/v1/admin/session`, `/v1/admin/users*` and accounts over the slot's database."""
    markers, outbox, erasures = events

    async def erase(user_id: UUID) -> None:
        erasures.append(user_id)

    admin, limiter, ports, hasher = access
    users = AdminUsers(transactions, directory, SpendReports(transactions, MOSCOW), ports)
    states = AccountStates(transactions, directory[0], markers, outbox)
    accounts = AdminAccounts(transactions, directory[0], hasher, directory[1], outbox, ports)
    return (
        build_admin_session_router(admin, ports, (limiter, COOKIES), MOSCOW.zone_name),
        build_admin_users_router(
            users, (states, AdminDeletions(transactions, markers, outbox, erase)), ports
        ),
        build_admin_accounts_router(accounts, passwords, ports),
    )


async def sign_in_admin(
    http: httpx.AsyncClient,
    password: str = ADMIN_PASSWORD,
    captcha_token: str | None = PASSED_CAPTCHA,
) -> httpx.Response:
    """Sign the admin in; the client keeps the cookie for the admin routes."""
    body = {"username": ADMIN_USERNAME, "password": password, "captcha_token": captcha_token}
    return await http.post("/v1/admin/session", json=body)
