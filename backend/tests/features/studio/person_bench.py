"""The person's Studio over HTTP: bearer tokens, agent's skill reader over the slot's database,
each person's plan as the test sets it, and the catalogue bench for the models."""

import uuid
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from uuid import UUID

import httpx
import pytest_asyncio
from prometheus_client import CollectorRegistry

from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.installed_skills import InstalledSkills
from gorbusha.features.agent.infrastructure.person_records import AgentSkillRecord
from gorbusha.features.billing.contracts import (
    ENTITLEMENTS,
    Audience,
    Capability,
    EntitlementSnapshot,
    EntitlementSource,
    EntitlementsUnavailableError,
    PlanLimits,
)
from gorbusha.features.identity.contracts import AUTHENTICATOR
from gorbusha.features.studio.application.person_prompts import PersonPrompts
from gorbusha.features.studio.application.person_settings import PersonSettings
from gorbusha.features.studio.application.prompt_skills import PersonPromptSkills
from gorbusha.features.studio.channels.http.studio_routes import build_studio_router
from gorbusha.features.studio.contracts.skills import PROMPT_SKILLS, SKILL_READER
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.billing.people_bench import BearerOfTheTest, bearer
from tests.features.studio.catalogue_bench import CatalogueBench, catalogue_bench
from tests.harness.database_access import DatabaseAccess

type Person = UUID


@dataclass
class Plans:
    """Each person's plan: frontier models for those listed; unreadable when asked."""

    frontier: set[UUID] = field(default_factory=set)
    unreadable: bool = False

    async def snapshot(self, user_id: UUID) -> EntitlementSnapshot:
        """The person's plan as billing would give it."""
        if self.unreadable:
            raise EntitlementsUnavailableError
        capabilities = frozenset({Capability.FRONTIER_MODELS} if user_id in self.frontier else ())
        return EntitlementSnapshot(
            user_id=user_id, plan_slug="pro", plan_name="Pro", audience=Audience.INDIVIDUAL,
            paid=True, in_grace=False, paid_until=None, limits=PlanLimits(None, None, None),
            capabilities=capabilities, source=EntitlementSource.PERSONAL, workspace_id=None,
            version=1,
        )  # fmt: skip


@dataclass(frozen=True, slots=True)
class PersonBench:
    """The routes, the catalogue underneath and the plans the test sets."""

    http: httpx.AsyncClient
    catalogue: CatalogueBench
    plans: Plans
    db: DatabaseAccess
    ports: PortDirectory

    async def install(self, person: Person, name: str, body: str = "Do it well.") -> UUID:
        """A skill the person installed, as agent keeps it."""
        user_id = person
        skill_id = uuid.uuid4()
        async with self.db.transactions.begin(TenancyScope(user_id)) as session:
            session.add(
                AgentSkillRecord(
                    id=skill_id, user_id=user_id, source="github", repo=f"acme/{name}",
                    skill_path="", ref="a" * 40, slug=name, body=body,
                )
            )  # fmt: skip
        return skill_id

    async def create(
        self, person: Person, body: Mapping[str, object], key: str | None = None
    ) -> httpx.Response:
        """A create with its key, a new one unless given."""
        headers = bearer(person) | {"Idempotency-Key": key or str(uuid.uuid4())}
        return await self.http.post("/v1/studio/prompts", json=body, headers=headers)


def someone() -> Person:
    """A new person of the database."""
    return uuid.uuid4()


@pytest_asyncio.fixture
async def person_bench(db: DatabaseAccess) -> AsyncIterator[PersonBench]:
    """Studio's person routes over the slot's database."""
    catalogue, plans = catalogue_bench(db), Plans()
    effects = EffectLedger(EffectKeyMetrics(CollectorRegistry()))
    ports = PortDirectory()
    ports.install(
        [
            AUTHENTICATOR.bind(BearerOfTheTest()),
            SKILL_READER.bind(InstalledSkills()),
            PROMPT_SKILLS.bind(PersonPromptSkills()),
            ENTITLEMENTS.bind(plans),
        ]
    )
    services = (
        PersonPrompts(db.transactions, (effects, ports)),
        PersonSettings(db.transactions, (catalogue.snapshot, ports)),
    )
    app = build_probe_app(extra=(build_studio_router(services, ports),)).app
    async with client_of(app) as http:
        yield PersonBench(http, catalogue, plans, db, ports)
