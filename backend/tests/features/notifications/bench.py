"""A notification bench over the slot: real routes, tables, Valkey limits and a fake provider."""

import base64
import uuid
from collections import deque
from collections.abc import AsyncIterator, Collection, Mapping
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID

import httpx
import pytest_asyncio
from cryptography.fernet import Fernet
from prometheus_client import CollectorRegistry
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    ADMIN_GATE,
    AUTHENTICATOR,
    AccountProfile,
)
from gorbusha.features.notifications.application.delivery import PushDelivery
from gorbusha.features.notifications.application.delivery_models import PushOptions
from gorbusha.features.notifications.application.fanout import Fanout
from gorbusha.features.notifications.application.preferences import (
    NotificationPreferencesService,
)
from gorbusha.features.notifications.application.queue import PushQueue
from gorbusha.features.notifications.application.subscriptions import PushSubscriptions
from gorbusha.features.notifications.channels.http.admin import build_admin_router
from gorbusha.features.notifications.channels.http.person import PersonParts, build_person_router
from gorbusha.features.notifications.domain.delivery import OutcomeKind, PushOutcome
from gorbusha.features.notifications.infrastructure.metrics import NotificationMetrics
from gorbusha.features.notifications.infrastructure.sealing import (
    PushCredentials,
    PushSealer,
)
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountMember,
    AccountMembership,
    AccountReader,
)
from gorbusha.features.workspaces.contracts.batches import (
    PUBLIC_ACCOUNTS,
    PublicAccountsReader,
)
from gorbusha.features.workspaces.domain.accounts import (
    AccountKind,
    AccountStatus,
    JobTitle,
)
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.billing.people_bench import BearerOfTheTest
from tests.harness.database_access import DatabaseAccess


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def subscription_payload(endpoint: str | None = None) -> dict[str, Any]:
    token = uuid.uuid4().hex
    return {
        "endpoint": endpoint or f"https://fcm.googleapis.com/fcm/send/{token}",
        "keys": {
            "p256dh": b64(b"\x04" + bytes(range(64))),
            "auth": b64(bytes(range(16))),
        },
        "device_name": "Test browser",
    }


class FakeAdminGate:
    """Admits one cookie value; everything else is 401."""

    def __init__(self, cookie: str = "admin-cookie") -> None:
        self.cookie = cookie

    async def admitted(self, cookie: str | None) -> bool:
        return cookie == self.cookie


class FakeProfiles:
    """Profiles with selected languages and addresses."""

    def __init__(self) -> None:
        self.languages: dict[UUID, str] = {}

    async def profile(self, session: AsyncSession, user_id: UUID) -> AccountProfile | None:
        del session
        return AccountProfile("Person", self.languages.get(user_id, "en"), None)

    async def names(self, session: AsyncSession, user_ids: Collection[UUID]) -> Mapping[UUID, str]:
        del session
        return dict.fromkeys(user_ids, "Person")


class FakeAccounts:
    """Account memberships and members for fanout tests."""

    def __init__(self) -> None:
        self.members_of: dict[UUID, list[UUID]] = {}
        self.account_kinds: dict[UUID, AccountKind] = {}
        self.names: dict[UUID, str] = {}

    async def public_accounts(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> dict[UUID, SimpleNamespace]:
        del session
        return {
            org_id: SimpleNamespace(name=self.names[org_id])
            for org_id in org_ids
            if org_id in self.names
        }

    async def members(self, session: AsyncSession, org_id: UUID) -> tuple[AccountMember, ...]:
        del session
        return tuple(
            AccountMember(user_id, JobTitle.HEAD, is_owner=False)
            for user_id in self.members_of.get(org_id, [])
        )

    async def memberships(
        self, session: AsyncSession, user_id: UUID
    ) -> tuple[AccountMembership, ...]:
        del session
        rows = []
        for org_id, kind in self.account_kinds.items():
            if user_id in self.members_of.get(org_id, []):
                rows.append(
                    AccountMembership(
                        org_id=org_id,
                        membership_id=uuid.uuid4(),
                        kind=kind,
                        status=AccountStatus.ACTIVE,
                        job_title=JobTitle.HEAD,
                        is_owner=False,
                        permissions=frozenset(),
                    )
                )
        return tuple(rows)


@dataclass
class FakeGateway:
    """A push provider that records calls and returns scripted outcomes."""

    outcomes: deque[PushOutcome] = field(default_factory=deque)
    calls: list[tuple[PushCredentials, str]] = field(default_factory=list)
    options: list[PushOptions] = field(default_factory=list)

    async def send(
        self, credentials: PushCredentials, payload: str, options: PushOptions
    ) -> PushOutcome:
        self.options.append(options)
        self.calls.append((credentials, payload))
        if self.outcomes:
            return self.outcomes.popleft()
        return PushOutcome(OutcomeKind.SENT, 201)


@dataclass(frozen=True, slots=True)
class NotificationsBench:
    """The HTTP client and the services behind the notification routes."""

    http: httpx.AsyncClient
    preferences: NotificationPreferencesService
    subscriptions: PushSubscriptions
    queue: PushQueue
    delivery: PushDelivery
    fanout: Fanout
    gateway: FakeGateway
    sealer: PushSealer
    transactions: Transactions
    ports: PortDirectory
    profiles: FakeProfiles
    accounts: FakeAccounts
    admin: FakeAdminGate


@pytest_asyncio.fixture
async def notifications_bench(
    db: DatabaseAccess, valkey: Redis
) -> AsyncIterator[NotificationsBench]:
    """Routes and services over the slot; tables and Valkey are emptied after the test."""
    ports = PortDirectory()
    profiles, accounts, admin = FakeProfiles(), FakeAccounts(), FakeAdminGate()
    ports.install(
        [
            AUTHENTICATOR.bind(BearerOfTheTest()),
            ACCOUNT_PROFILE_READER.bind(profiles),
            ADMIN_GATE.bind(admin),
            ACCOUNT_READER.bind(cast("AccountReader", accounts)),
            PUBLIC_ACCOUNTS.bind(cast("PublicAccountsReader", accounts)),
        ]
    )
    gateway = FakeGateway()
    ring = FernetKeyRing(SecretStr(Fernet.generate_key().decode()))
    sealer = PushSealer(ring)
    metrics = NotificationMetrics(CollectorRegistry())
    preferences = NotificationPreferencesService(db.transactions)
    subscriptions = PushSubscriptions(db.transactions, sealer)
    queue = PushQueue(db.transactions)
    delivery = PushDelivery(db.transactions, sealer, gateway, metrics)
    fanout = Fanout(db.transactions, ports, queue)
    limiter = RateLimiter(valkey, KeyValueMetrics(CollectorRegistry()))
    parts = PersonParts(
        preferences=preferences,
        subscriptions=subscriptions,
        queue=queue,
        transactions=db.transactions,
        ports=ports,
        limiter=limiter,
        push_enabled=True,
        vapid_public_key=(
            "BAdLouQyLdaNb_A2Ke0ok1XP8W-VyRHFo0pQR2d2YGIPSOXrrFGZ0bn5BFx_vEY4XXjengQmLl47OawixxSNNuk"
        ),
    )
    routers = (
        *build_person_router(parts),
        build_admin_router(queue, ports, limiter),
    )
    async with client_of(build_probe_app(extra=routers).app) as http:
        yield NotificationsBench(
            http, preferences, subscriptions, queue, delivery, fanout, gateway,
            sealer, db.transactions, ports, profiles, accounts, admin,
        )  # fmt: skip


def bearer(person: UUID) -> dict[str, str]:
    """The Authorization header of a person."""
    return {"Authorization": f"Bearer person:{person}"}


def admin_headers(cookie: str = "admin-cookie") -> dict[str, str]:
    return {"Cookie": f"gorbusha_admin={cookie}"}


__all__ = [
    "FakeAdminGate",
    "FakeGateway",
    "FakeProfiles",
    "NotificationsBench",
    "admin_headers",
    "b64",
    "bearer",
    "notifications_bench",
    "subscription_payload",
]
