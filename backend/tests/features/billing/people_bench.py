"""The person's billing routes over the entitlement bench, with stand-in sign-in and profiles.

A bearer token `person:<uuid>` signs that person in; their country comes from the
test's profile map, as identity's profile reader would give it.
"""

from collections.abc import AsyncIterator, Collection, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus
from uuid import UUID

import httpx
import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.application.minutes import MinutesMeter
from gorbusha.features.billing.application.people_views import PeopleViews
from gorbusha.features.billing.application.sales import SalesInquiries
from gorbusha.features.billing.channels.http.plans import build_plans_router
from gorbusha.features.billing.channels.http.usage import build_usage_router
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AUTHENTICATOR,
    AccountProfile,
    Principal,
)
from tests.core.web.probe_app import build_probe_app, client_of
from tests.doubles.business_calendar import MOSCOW
from tests.features.billing.entitlement_bench import EntitlementBench


class BearerOfTheTest:
    """Signs in `person:<uuid>` tokens."""

    async def principal(self, bearer_token: str) -> Principal:
        """The person the token names."""
        kind, _, user = bearer_token.partition(":")
        if kind != "person":
            raise AppError("invalid_token", HTTPStatus.UNAUTHORIZED)
        return Principal(UUID(user), 0)


@dataclass
class Countries:
    """Each person's country, as identity's profile reader gives it."""

    by_person: dict[UUID, str | None] = field(default_factory=dict)

    async def profile(self, session: AsyncSession, user_id: UUID) -> AccountProfile | None:
        """The person's profile with their country."""
        del session
        return AccountProfile("Person", "en", None, self.by_person.get(user_id))

    async def names(self, session: AsyncSession, user_ids: Collection[UUID]) -> Mapping[UUID, str]:
        """Every person is "Person" here."""
        del session
        return dict.fromkeys(user_ids, "Person")

    async def avatar_urls(self, user_ids: Collection[UUID]) -> Mapping[UUID, str | None]:
        """The test's people have no photos."""
        return dict.fromkeys(user_ids, None)


@dataclass(frozen=True, slots=True)
class PeopleBench:
    """The HTTP client of the person's routes and what tests set."""

    http: httpx.AsyncClient
    countries: Countries
    entitlements: EntitlementBench
    inquiries: SalesInquiries


def bearer(person: UUID) -> dict[str, str]:
    """The Authorization header of a person."""
    user_id = person
    return {"Authorization": f"Bearer person:{user_id}"}


@pytest_asyncio.fixture
async def people(entitlements: EntitlementBench, valkey: Redis) -> AsyncIterator[PeopleBench]:
    """The bench over the slot's database and Valkey."""
    countries = Countries()
    ports = PortDirectory()
    ports.install([AUTHENTICATOR.bind(BearerOfTheTest()), ACCOUNT_PROFILE_READER.bind(countries)])
    transactions = entitlements.db.transactions
    meter = MinutesMeter(
        transactions, (entitlements.snapshots, ports), entitlements.clock, business=MOSCOW
    )
    views = PeopleViews(
        transactions, (entitlements.snapshots, meter, ports), entitlements.clock, business=MOSCOW
    )
    inquiries = SalesInquiries(transactions, entitlements.ledger_outbox)
    limiter = RateLimiter(valkey, KeyValueMetrics(CollectorRegistry()))
    routers = (
        build_plans_router(views, inquiries, ports, limiter),
        build_usage_router(views, ports),
    )
    async with client_of(build_probe_app(extra=routers).app) as http:
        yield PeopleBench(http, countries, entitlements, inquiries)
