"""Meetings' routes over the slot's database, with an SFU double and the doubles of the ports."""

import uuid
from collections.abc import AsyncIterator, Collection, Mapping
from dataclasses import dataclass, field
from typing import cast

import httpx
import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.access.accounts import JobTitle
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS, EntitlementSnapshot, EntitlementSource
from gorbusha.features.billing.domain.plans import Audience, PlanLimits
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AUTHENTICATOR,
    AccountProfile,
)
from gorbusha.features.meetings.application.chat import Chat
from gorbusha.features.meetings.application.joining import JoinDesk
from gorbusha.features.meetings.application.passes import PassCheck
from gorbusha.features.meetings.application.removals import Removals
from gorbusha.features.meetings.application.rooms import RoomBook
from gorbusha.features.meetings.channels.http.chat import build_chat_router
from gorbusha.features.meetings.channels.http.joining import build_joining_router
from gorbusha.features.meetings.channels.http.rooms import build_rooms_router
from gorbusha.features.meetings.infrastructure.room_passes import RoomPasses
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    MEMBERSHIP_READER,
    AccountKind,
    AccountMembership,
    AccountReader,
    AccountStatus,
    Permission,
)
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.billing.people_bench import BearerOfTheTest
from tests.features.meetings.sfu_double import NOW, SfuDouble
from tests.features.memory.facts_api_bench import Spaces
from tests.harness.database_access import DatabaseAccess

ORIGIN = "https://gorbusha.tech"
PLATFORM_CEILING = 6


@dataclass
class People:
    """The plan's ceiling of every owner and the names of signed-in people."""

    room_participants: int | None = None
    named: dict[uuid.UUID, str] = field(default_factory=dict)
    paid: bool = True
    file_manager_gb: int | None = None
    account_of: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)

    async def memberships(
        self, session: AsyncSession, user_id: uuid.UUID
    ) -> tuple[AccountMembership, ...]:
        """The accounts the test put the person in, as their head."""
        del session
        org = self.account_of.get(user_id)
        if org is None:
            return ()
        return (
            AccountMembership(
                org_id=org,
                membership_id=uuid.uuid4(),
                kind=AccountKind.SUPPLIER,
                status=AccountStatus.ACTIVE,
                job_title=JobTitle.HEAD,
                is_owner=True,
                permissions=frozenset(Permission),
            ),
        )

    async def snapshot(self, user_id: uuid.UUID) -> EntitlementSnapshot:
        """A plan with the test's ceiling."""
        return EntitlementSnapshot(
            user_id=user_id, plan_slug="pro", plan_name="Pro", audience=Audience.INDIVIDUAL,
            paid=self.paid, in_grace=False, paid_until=None,
            limits=PlanLimits(
                None, self.file_manager_gb, None, room_participants=self.room_participants
            ),
            capabilities=frozenset(), source=EntitlementSource.PERSONAL, workspace_id=None,
            version=1,
        )  # fmt: skip

    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        """The person's name."""
        del session
        name = self.named.get(user_id)
        return None if name is None else AccountProfile(name, "ru", None)

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        """The names of the people among the ids."""
        del session
        return {user_id: self.named[user_id] for user_id in user_ids if user_id in self.named}


@dataclass(frozen=True, slots=True)
class RoomsBench:
    """The routes, the doubles behind them and the slot's database."""

    http: httpx.AsyncClient
    db: DatabaseAccess
    sfu: SfuDouble
    spaces: Spaces
    people: People

    def bearer(self, person: uuid.UUID) -> Mapping[str, str]:
        """The person's authorization header."""
        return {"Authorization": f"Bearer person:{person}"}


@pytest_asyncio.fixture
async def rooms_bench(db: DatabaseAccess, valkey: Redis) -> AsyncIterator[RoomsBench]:
    sfu, spaces, people = SfuDouble(), Spaces(), People()
    ports = PortDirectory()
    ports.install(
        [
            AUTHENTICATOR.bind(BearerOfTheTest()),
            MEMBERSHIP_READER.bind(spaces),
            ENTITLEMENTS.bind(people),
            ACCOUNT_PROFILE_READER.bind(people),
            ACCOUNT_READER.bind(cast("AccountReader", people)),
        ]
    )
    registry = CollectorRegistry()
    effects = EffectLedger(EffectKeyMetrics(registry))
    book = RoomBook(db.transactions, (effects, ports), sfu, lambda: NOW)
    passes = RoomPasses(valkey)
    desk = JoinDesk(db.transactions, (sfu, passes, ports), PLATFORM_CEILING, lambda: NOW)
    limiter = RateLimiter(valkey, KeyValueMetrics(registry))
    routers = (
        build_rooms_router(
            (book, Removals(db.transactions, sfu, passes)),
            db.transactions,
            ports,
            ORIGIN,
        ),
        build_joining_router(desk, PassCheck(db.transactions, passes), ports, limiter),
        build_chat_router(
            Chat(db.transactions, (effects, limiter, sfu), lambda: NOW),
            PassCheck(db.transactions, passes),
        ),
    )
    async with client_of(build_probe_app(extra=routers).app) as http:
        yield RoomsBench(http, db, sfu, spaces, people)
