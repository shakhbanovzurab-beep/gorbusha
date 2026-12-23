"""The agent slice as composition sees it (agent plan §3.1).

Step 1 published the contract, the event and the domain; step 2 added the tables and the
handler of a person's data; step 3 Settings > Leo and its four switches of the
native `/v1/auth/me`; step 4 the threads and their history, with a workspace's threads
following the person's membership; step 5a the run — admitted and streamed by the API, driven
by the workers of the `agent` queue, swept when its worker is lost (AG-D12); step 5b its
context, a thread's title and summary, and the run's telemetry and objectives; step 6 the
tools — Leo's own `core` toolset, the routing of every slice's toolsets and the rounds that
call them. The Action Gateway and the cabinet's other routes join in the later steps.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import APIRouter
from opentelemetry.trace import Tracer

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts, QueueCompanion
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.agent.application.account_data import ACCOUNT_DATA, AgentAccountData
from gorbusha.features.agent.application.action_cards import ActionCards
from gorbusha.features.agent.application.action_decisions import ActionDecisions
from gorbusha.features.agent.application.action_inbox import ActionInbox
from gorbusha.features.agent.application.after_turn import AfterTurn
from gorbusha.features.agent.application.case_care import CasePurge
from gorbusha.features.agent.application.clarification_sweeps import ClarificationSweeps
from gorbusha.features.agent.application.clarifications import Clarifications
from gorbusha.features.agent.application.departures import Departures
from gorbusha.features.agent.application.feedback import Feedback
from gorbusha.features.agent.application.fleet_presence import present_in_fleet
from gorbusha.features.agent.application.history import History
from gorbusha.features.agent.application.installed_skills import InstalledSkills
from gorbusha.features.agent.application.leo_models import CatalogueLeoModels
from gorbusha.features.agent.application.lost_runs import LostRuns
from gorbusha.features.agent.application.memory_context import MemoryContext
from gorbusha.features.agent.application.person_words import AgentPersonWords
from gorbusha.features.agent.application.preferences import AgentPreferences
from gorbusha.features.agent.application.proposal_port import PortProposals
from gorbusha.features.agent.application.result_pages import ResultPages
from gorbusha.features.agent.application.run_attachments import AttachmentReader
from gorbusha.features.agent.application.run_close import RunCloser
from gorbusha.features.agent.application.run_context import ContextBuilder
from gorbusha.features.agent.application.run_engine import RunEngine
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_progress import RunProgressStore
from gorbusha.features.agent.application.run_registry import RunRegistry
from gorbusha.features.agent.application.run_sources import RunSources
from gorbusha.features.agent.application.run_streams import RunStreams
from gorbusha.features.agent.application.run_telemetry import RunTelemetry
from gorbusha.features.agent.application.thread_care import ThreadCare
from gorbusha.features.agent.application.threads import Threads
from gorbusha.features.agent.application.title_backfill import TitleBackfill
from gorbusha.features.agent.application.title_models import TitleModels
from gorbusha.features.agent.application.tool_offer import TurnRouting
from gorbusha.features.agent.application.tool_parts import ToolParts
from gorbusha.features.agent.application.tool_registry import ToolRegistry
from gorbusha.features.agent.application.turn_commit import TurnParts
from gorbusha.features.agent.application.turn_start import TurnStarter
from gorbusha.features.agent.assembly import (
    action_gateway,
    card_proposer,
    native_proxy,
    own_tools,
    platform_images,
    skill_store,
    tool_bulkhead,
    voice_turns,
)
from gorbusha.features.agent.channels.agent_tools import CORE_TOOLS
from gorbusha.features.agent.channels.http.actions import build_actions_router
from gorbusha.features.agent.channels.http.callers import operator_mount, person_mount
from gorbusha.features.agent.channels.http.clarifications import build_clarifications_router
from gorbusha.features.agent.channels.http.feedback import build_feedback_router
from gorbusha.features.agent.channels.http.images import build_images_router
from gorbusha.features.agent.channels.http.native_proxy import build_native_proxy_router
from gorbusha.features.agent.channels.http.settings import build_settings_router
from gorbusha.features.agent.channels.http.skills import build_skills_router
from gorbusha.features.agent.channels.http.threads import build_threads_router
from gorbusha.features.agent.channels.http.turns import build_turns_router
from gorbusha.features.agent.channels.image_specs import IMAGE_TOOLS
from gorbusha.features.agent.channels.oversight_tools import OVERSIGHT_TOOLS
from gorbusha.features.agent.channels.platform_specs import PLATFORM_TOOLS
from gorbusha.features.agent.channels.skill_removal import skill_removal
from gorbusha.features.agent.channels.subscriptions import subscriptions
from gorbusha.features.agent.channels.tasks import PERIODIC_JOBS, Handlers, task_handlers
from gorbusha.features.agent.channels.web_tools import WEB_TOOLS
from gorbusha.features.agent.contracts import ACTION_PROPOSALS
from gorbusha.features.agent.contracts.events import SkillRemoved, TurnCompleted
from gorbusha.features.agent.contracts.memory import PERSON_WORDS
from gorbusha.features.agent.contracts.voice import VOICE_TURNS
from gorbusha.features.agent.infrastructure.clarification_records import CLARIFICATION_MODELS
from gorbusha.features.agent.infrastructure.feedback_metrics import FeedbackMetrics
from gorbusha.features.agent.infrastructure.fleet import Fleet
from gorbusha.features.agent.infrastructure.github_skills import github_client
from gorbusha.features.agent.infrastructure.image_records import IMAGE_MODELS
from gorbusha.features.agent.infrastructure.log_tail import LogTail
from gorbusha.features.agent.infrastructure.person_records import PERSON_MODELS
from gorbusha.features.agent.infrastructure.profile_key import profile_boundary_key
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.run_metrics import RunMetrics
from gorbusha.features.agent.infrastructure.run_records import RUN_MODELS
from gorbusha.features.agent.infrastructure.skills_directory import directory_client
from gorbusha.features.agent.infrastructure.thread_lease import ThreadLeases
from gorbusha.features.agent.infrastructure.thread_records import THREAD_MODELS
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics
from gorbusha.features.agent.infrastructure.turn_graph import turn_graph
from gorbusha.features.agent.infrastructure.turn_saver import TurnSaver
from gorbusha.features.agent.objectives import AGENT_MONITORS, AGENT_OBJECTIVES, AGENT_TRACKED
from gorbusha.features.agent.settings import AgentSettings, agent_model_set
from gorbusha.features.identity.contracts import ME_CONTRIBUTIONS
from gorbusha.features.studio.contracts.skills import SKILL_READER

# Трассировщик среза: спаны хода Leo (agent.run, agent.context) без единого слова разговора.
TRACER_NAME = "gorbusha.agent"


def tool_parts(
    services: CoreServices, tracer: Tracer
) -> tuple[ToolParts, ResultPages, ActionCards, Clarifications]:
    """A run's tools: stored results, sources, the bulkhead, metrics, cards and questions."""
    ports = services.ports
    pages = ResultPages(services.transactions, ports)
    cards = ActionCards(services.agent_tools, ports)
    clarifications = Clarifications(services.transactions, services.tasks)
    tools = ToolParts(
        pages, RunSources(services.transactions, ports), tool_bulkhead(services.role),
        ToolMetrics(services.registry), tracer, card_proposer(services, cards), clarifications,
    )  # fmt: skip
    return tools, pages, cards, clarifications


def context_builder(services: CoreServices, ports: PortDirectory) -> ContextBuilder:
    """The turn's context, its profile core's boundary keyed to the platform's key."""
    memory = MemoryContext(ports, profile_boundary_key(services.settings.crypto))
    return ContextBuilder(ports, memory=memory)


@dataclass(frozen=True, slots=True)
class EngineWiring:
    """The parts a run engine is wired over."""

    run_log: RunLog
    leases: ThreadLeases
    fleet: Fleet
    registry: RunRegistry
    context: ContextBuilder
    routing: TurnRouting
    tools: ToolParts
    frames: TurnSaver
    metrics: RunMetrics
    tracer: Tracer
    pages: ResultPages


def run_engine(services: CoreServices, wiring: EngineWiring) -> RunEngine:
    """The worker's run engine over the slice's services and wiring."""
    settings = services.settings.features.get(AgentSettings)
    return RunEngine(
        EngineParts(
            services.transactions, services.ai, settings.standard_route(),
            wiring.run_log, wiring.leases, wiring.fleet, wiring.registry, services.outbox,
            turn_graph(wiring.frames), wiring.frames, wiring.context, wiring.routing,
            wiring.tools, RunTelemetry(wiring.metrics, wiring.tracer),
            AttachmentReader(
                services.transactions, (services.objects, DocumentReader(), wiring.pages)
            ),
            RunProgressStore(services.transactions), ports=services.ports,
            context_tokens=services.settings.ai_guards.ai_max_context_tokens,
            model_context_tokens=services.settings.ai_guards.ai_model_context_tokens,
            model_providers=services.settings.ai.ai_model_providers,
        ),
        services.tasks,
    )  # fmt: skip


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Settings > Leo, threads, turns and runs, departures and the person's data handler."""
    transactions, ports, valkey = services.transactions, services.ports, services.valkey
    preferences = AgentPreferences(transactions, CatalogueLeoModels(ports))
    departures = Departures(transactions, ports)
    threads = Threads(transactions, (ports, services.effects))
    run_log, leases, fleet = RunLog(valkey), ThreadLeases(valkey), Fleet(valkey)
    tail, registry = LogTail(valkey, run_log), RunRegistry(leases, fleet)
    settings = services.settings.features.get(AgentSettings)
    skill_clients = (github_client(settings.github_token()), directory_client())
    tracer = services.tracer_provider.get_tracer(TRACER_NAME)
    metrics, context = RunMetrics(services.registry), context_builder(services, ports)
    tools, pages, cards, clarifications = tool_parts(services, tracer)
    routing, frames = TurnRouting(ToolRegistry(services.agent_tools), ports), TurnSaver(valkey)
    wiring = EngineWiring(
        run_log, leases, fleet, registry, context, routing, tools, frames, metrics, tracer, pages
    )
    engine = run_engine(services, wiring)
    starter = TurnStarter(
        TurnParts(transactions, ports, services.effects, services.rate_limiter, services.tasks,
                  run_log, leases, fleet, threads, frames,
                  legacy_route=settings.standard_route() is not None,
                  controlled_determinism=settings.agent_controlled_determinism,
        )
    )  # fmt: skip
    streams = RunStreams(transactions, (run_log, tail), leases, metrics)
    lost_runs = LostRuns(transactions, (run_log, leases, fleet), metrics, services.tasks)
    utility = settings.utility_route()
    titles = TitleModels((ports, transactions), standard=settings.standard_route(), utility=utility)
    care = ThreadCare(transactions, (services.ai, utility), ports, titles)
    decisions, actions = action_gateway(services, cards, (run_log, frames), pages)
    feedback = Feedback((transactions, ports, threads), FeedbackMetrics(services.registry))
    voice = voice_turns(services, (threads, routing, tools, cards, decisions, context.memory))
    images = platform_images(services, settings)
    closer = RunCloser((transactions, services.outbox), (run_log, frames))
    clarification_sweeps = ClarificationSweeps(transactions, (services.tasks, closer))
    upkeep = Handlers(
        departures, lost_runs, engine, care, actions, (CasePurge(transactions), images),
        TitleBackfill(transactions, services.tasks), clarification_sweeps,
    )  # fmt: skip
    proposals = PortProposals(transactions, (services.agent_tools, cards, threads))
    history, inbox = History(transactions, threads, cards), ActionInbox(transactions, cards)
    try:
        yield FeatureParts(
            http_routers=(
                build_settings_router(preferences, ports),
                *_conversations(
                    ((threads, history), (starter, streams), (decisions, inbox), clarifications),
                    ports,
                ),
                build_feedback_router(feedback, ports),
                build_native_proxy_router(native_proxy(services, settings), ports),
                build_skills_router(skill_store(services, skill_clients), ports),
                build_images_router(images, operator_mount(ports)),
            ),
            task_handlers=task_handlers(upkeep),
            subscriptions=(
                *subscriptions(departures, AfterTurn(services.tasks)),
                skill_removal(services.ports),
            ),
            periodic_jobs=PERIODIC_JOBS,
            agent_tools=own_tools(services, pages, (settings, images)),
            queue_companions=(QueueCompanion(TaskQueue.AGENT, lambda: present_in_fleet(fleet)),),
            provides=(
                ACCOUNT_DATA_HANDLERS.bind(AgentAccountData(transactions, valkey)),
                ACTION_PROPOSALS.bind(proposals),
                ME_CONTRIBUTIONS.bind(preferences),
                SKILL_READER.bind(InstalledSkills()),
                PERSON_WORDS.bind(AgentPersonWords()),
                VOICE_TURNS.bind(voice),
            ),
        )
    finally:
        await tail.close()
        await registry.close()
        await asyncio.gather(*(client.aclose() for client in skill_clients))


def _conversations(
    parts: tuple[
        tuple[Threads, History],
        tuple[TurnStarter, RunStreams],
        tuple[ActionDecisions, ActionInbox],
        Clarifications,
    ],
    ports: PortDirectory,
) -> tuple[APIRouter, ...]:
    """Threads, turns, cards and questions for a person and for the operator."""
    threads, turns, actions, clarifications = parts
    return tuple(
        router
        for mount in (person_mount(ports), operator_mount(ports))
        for router in (
            build_threads_router(threads, mount),
            build_turns_router(turns, mount),
            build_actions_router(actions, mount),
            build_clarifications_router(clarifications, mount),
        )
    )


AGENT = FeatureModule(
    name="agent",
    build=build,
    models=(*THREAD_MODELS, *RUN_MODELS, *PERSON_MODELS, *IMAGE_MODELS, *CLARIFICATION_MODELS),
    events=(TurnCompleted, SkillRemoved),
    settings=(AgentSettings,),
    production_checks=(agent_model_set,),
    agent_tools=(*CORE_TOOLS, *WEB_TOOLS, *PLATFORM_TOOLS, *IMAGE_TOOLS, *OVERSIGHT_TOOLS),
    objectives=AGENT_OBJECTIVES,
    monitors=AGENT_MONITORS,
    tracked=AGENT_TRACKED,
    account_data=(ACCOUNT_DATA,),
)
