"""The decisions slice as composition sees it (decisions plan §3.1).

Step 1 published the contract, the domain and the three policies of this plan; step 2 added
the tables and the declaration of what they hold of a person — nothing that outlives its
partition; step 3 the engine bound to `DECISION_LAYER`: the versions in force, Jev through
the provider port with the caller waiting only the policy's deadline, records written in
batches off every path, and the daily check that Jev's endpoint keeps nothing; step 5 binds the
agent's `FrictionJudge` (`action.friction`), step 6 its `TurnRouter` (`turn.route`), step 7
its `InjectionJudge` (`content.injection`), and the owner's bounded exception its
`VoiceApprovalJudge` (`voice.approval`).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import partial
from typing import Final

import httpx
import structlog

from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.ai.adapters.openrouter_endpoints import zero_retention
from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.agent.contracts import FRICTION_JUDGE, INJECTION_JUDGE, TURN_ROUTER
from gorbusha.features.agent.contracts.effort import TURN_EFFORT_JUDGE
from gorbusha.features.agent.contracts.voice import VOICE_APPROVAL_JUDGE
from gorbusha.features.decisions.application.asking import Asker
from gorbusha.features.decisions.application.engine import DecisionEngine
from gorbusha.features.decisions.application.in_force import PoliciesInForce
from gorbusha.features.decisions.application.model_admin import DecisionModelAdmin
from gorbusha.features.decisions.application.recording import Recorder
from gorbusha.features.decisions.application.reliability import ReliabilityPass
from gorbusha.features.decisions.channels.agent_ports import (
    AgentEffortJudge,
    AgentFrictionJudge,
    AgentInjectionJudge,
    AgentTurnRouter,
    AgentVoiceApprovalJudge,
)
from gorbusha.features.decisions.channels.http.admin_model import build_admin_decision_model_router
from gorbusha.features.decisions.channels.tasks import (
    PERIODIC_JOBS,
    reliability_count,
    zero_retention_check,
)
from gorbusha.features.decisions.contracts import DECISION_LAYER
from gorbusha.features.decisions.domain.policies import policies_by_key
from gorbusha.features.decisions.infrastructure.metrics import DecisionMetrics
from gorbusha.features.decisions.infrastructure.model_choice import DecisionModelChoice
from gorbusha.features.decisions.infrastructure.policy_store import PolicyStore
from gorbusha.features.decisions.infrastructure.provider_terms import ProviderTerms
from gorbusha.features.decisions.infrastructure.record_writer import RecordWriter
from gorbusha.features.decisions.infrastructure.records import (
    DECISION_MODELS,
    DecisionOutcomeRow,
    DecisionRow,
)
from gorbusha.features.decisions.infrastructure.state_key import state_hash_key
from gorbusha.features.decisions.objectives import (
    DECISIONS_MONITORS,
    DECISIONS_OBJECTIVES,
    DECISIONS_TRACKED,
)
from gorbusha.features.decisions.settings import DecisionsSettings

# Трассировщик среза: спаны decision.<точка> без состояния и текста.
log = structlog.stdlib.get_logger(__name__)
TRACER_NAME: Final = "gorbusha.decisions"
# Записи — только идентификаторы, числа и коды без id человека: истекают со своей партицией.
ACCOUNT_DATA: Final = AccountDataSpec(
    "decisions",
    tuple(
        TableCoverage(model.__tablename__, Treatment.EXPIRES)
        for model in (DecisionRow, DecisionOutcomeRow)
    ),
)
PUBLIC_API_TIMEOUT: Final = httpx.Timeout(30.0, connect=5.0)


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The engine and its writer for this process; on stop, the calls in flight land first."""
    settings = services.settings.features.get(DecisionsSettings)
    metrics = DecisionMetrics(services.registry)
    choice = DecisionModelChoice(services.transactions, settings.decisions_jev_model)
    terms = ProviderTerms(services.valkey, choice.current, services.registry)

    async def route() -> ModelRoute:
        return ModelRoute(ModelRef(Provider.OPENROUTER, await choice.current()))

    writer = RecordWriter(services.transactions, metrics)
    recorder = Recorder(
        writer, terms, metrics, partial(datetime.now, UTC), state_hash_key(services.settings.crypto)
    )
    engine = DecisionEngine(
        (
            PoliciesInForce(PolicyStore(services.transactions), policies_by_key()),
            Asker(services.ai, route, terms.endpoints),
            recorder,
        ),
        (metrics, services.tracer_provider.get_tracer(TRACER_NAME)),
        max_in_flight=settings.decisions_max_in_flight,
    )
    check = partial(zero_retention_check, terms=terms, model_in_force=choice.current)
    counting = ReliabilityPass(services.transactions, policies_by_key(), partial(datetime.now, UTC))
    async with httpx.AsyncClient(timeout=PUBLIC_API_TIMEOUT) as client, writer.running():

        async def zero_retention_of(model: str) -> tuple[str, ...] | None:
            try:
                return await zero_retention(client, model)
            except httpx.HTTPError as error:
                log.warning("Нулевое хранение модели не проверено", error=type(error).__name__)
                return None

        admin = DecisionModelAdmin(choice, terms, services.ai_listing.openrouter, zero_retention_of)
        try:
            yield FeatureParts(
                http_routers=(build_admin_decision_model_router(admin, services.ports),),
                task_handlers=(check(client), reliability_count(counting)),
                periodic_jobs=PERIODIC_JOBS,
                provides=(
                    DECISION_LAYER.bind(engine),
                    FRICTION_JUDGE.bind(AgentFrictionJudge(engine)),
                    TURN_ROUTER.bind(AgentTurnRouter(engine)),
                    INJECTION_JUDGE.bind(AgentInjectionJudge(engine)),
                    VOICE_APPROVAL_JUDGE.bind(AgentVoiceApprovalJudge(engine)),
                    TURN_EFFORT_JUDGE.bind(AgentEffortJudge(engine)),
                ),
            )
        finally:
            await engine.drain()


DECISIONS = FeatureModule(
    name="decisions",
    build=build,
    models=DECISION_MODELS,
    settings=(DecisionsSettings,),
    account_data=(ACCOUNT_DATA,),
    objectives=DECISIONS_OBJECTIVES,
    monitors=DECISIONS_MONITORS,
    tracked=DECISIONS_TRACKED,
)
