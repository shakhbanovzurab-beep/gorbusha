"""The studio slice as composition sees it (studio plan §3.1, ADR 0074).

Step 1 published the contracts — `MODEL_ROUTES`, `MODEL_CATALOGUE`, `PROMPT_RESOLVER` and the
two events — and the domain: roles, the catalogue and the tier a price proposes, defaults per
role, the resolution of a model, a person's prompts, skills and context, the platform layer
and its versions. Step 2 the tables — the platform's in the database, a person's in each —
and the handler of what studio holds of a person. Step 3a the catalogue: models added from
OpenRouter's list, switched, retired, their tier decided, defaults per role under row locks,
the process's snapshot and `MODEL_CATALOGUE`. Step 3b the daily refresh from OpenRouter's
list. Step 4 Admin > AI models on `/v1/admin/ai-models*`. Step 6 the platform layer: its
draft, publish, versions and restore on `/v1/admin/platform-prompts*`, and the published layer
in the snapshot. Step 8 the person's Studio on `/v1/studio/*` — the context, prompts with
their skills, the prompt per role, the models on the plan and the role settings — and the
port through which agent takes an uninstalled skill off the prompts. Step 10 the resolution
for people: `MODEL_ROUTES` with billing's allowance inside the route, and `PROMPT_RESOLVER` with the
platform layer, a person's role prompt and their context. Step 13 Leo's `studio` toolset:
reading the person's "About you" and rewriting it on a card, never over MCP.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.ai.keys import ProviderKeyStore
from gorbusha.core.ai.spend.standing import (
    Credits,
    OpenRouterCredits,
    management_client,
    openrouter_key_accepted,
)
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.studio.application.account_data import ACCOUNT_DATA, StudioAccountData
from gorbusha.features.studio.application.ai_models_screen import AiModelsScreen
from gorbusha.features.studio.application.catalogue_admin import CatalogueAdmin
from gorbusha.features.studio.application.catalogue_refresh import CatalogueRefresh
from gorbusha.features.studio.application.model_routes import StudioModelRoutes
from gorbusha.features.studio.application.offers import CatalogueOffers
from gorbusha.features.studio.application.person_prompts import PersonPrompts
from gorbusha.features.studio.application.person_settings import PersonSettings
from gorbusha.features.studio.application.platform_prompts import PlatformPrompts
from gorbusha.features.studio.application.platform_reader import PlatformPromptReader
from gorbusha.features.studio.application.prompt_resolver import StudioPromptResolver
from gorbusha.features.studio.application.prompt_skills import PersonPromptSkills
from gorbusha.features.studio.channels.agent_tool_handlers import StudioTools
from gorbusha.features.studio.channels.agent_tools import STUDIO_TOOLS
from gorbusha.features.studio.channels.http.admin_ai_models import build_admin_ai_models_router
from gorbusha.features.studio.channels.http.admin_openrouter import build_admin_openrouter_router
from gorbusha.features.studio.channels.http.admin_platform_prompts import (
    build_admin_platform_prompts_router,
)
from gorbusha.features.studio.channels.http.studio_routes import build_studio_router
from gorbusha.features.studio.channels.tasks import PERIODIC_JOBS, refresh_tick
from gorbusha.features.studio.contracts import MODEL_CATALOGUE, MODEL_ROUTES, PROMPT_RESOLVER
from gorbusha.features.studio.contracts.events import STUDIO_EVENTS
from gorbusha.features.studio.contracts.skills import PROMPT_SKILLS
from gorbusha.features.studio.infrastructure.metrics import StudioMetrics
from gorbusha.features.studio.infrastructure.person_records import PERSON_MODELS
from gorbusha.features.studio.infrastructure.platform_records import PLATFORM_MODELS
from gorbusha.features.studio.infrastructure.platform_snapshot import PlatformSnapshot
from gorbusha.features.studio.infrastructure.route_metrics import RouteMetrics
from gorbusha.features.studio.settings import StudioSettings


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Studio's parts for this process."""
    snapshot = PlatformSnapshot(services.transactions, services.registry)
    settings = services.settings.features.get(StudioSettings)
    line = settings.studio_frontier_output_usd_per_m
    sources = (services.ai_listing, services.outbox, snapshot)
    refresh = CatalogueRefresh(
        services.transactions, (*sources, StudioMetrics(services.registry)), line
    )
    admin = CatalogueAdmin(services.transactions, sources, line)
    crypto = services.settings.crypto
    ring = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    keys = ProviderKeyStore(
        services.transactions, ring, services.settings.ai.openrouter_management_key
    )

    async def credits(token: str, *, fresh: bool) -> Credits | None:
        client = management_client(token)
        try:
            return await OpenRouterCredits(client).credits(fresh=fresh)
        finally:
            await client.aclose()

    async def verify(token: str) -> bool | None:
        client = management_client(token)
        try:
            return await openrouter_key_accepted(client)
        finally:
            await client.aclose()

    screen = AiModelsScreen(
        services.transactions,
        (services.ai_spend.reports, services.ai_listing),
        keys,
        credits,
        verify=verify,
    )
    prompts = PlatformPrompts(services.transactions, (services.effects, snapshot))
    metrics = RouteMetrics(services.registry)
    resolver = StudioPromptResolver(PlatformPromptReader(snapshot), services.ports, metrics)
    person = (
        PersonPrompts(services.transactions, (services.effects, services.ports)),
        PersonSettings(services.transactions, (snapshot, services.ports)),
    )
    yield FeatureParts(
        http_routers=(
            build_admin_ai_models_router((admin, screen), services.ports),
            build_admin_openrouter_router(screen, services.ports),
            build_admin_platform_prompts_router(prompts, services.ports),
            build_studio_router(person, services.ports),
        ),
        task_handlers=(refresh_tick(refresh),),
        agent_tools=StudioTools(
            services.transactions, ActionItems(services.effects, services.outbox)
        ).bound(),
        periodic_jobs=PERIODIC_JOBS,
        provides=(
            ACCOUNT_DATA_HANDLERS.bind(StudioAccountData(services.transactions)),
            MODEL_CATALOGUE.bind(CatalogueOffers(snapshot)),
            MODEL_ROUTES.bind(StudioModelRoutes(snapshot, services.ports, metrics)),
            PROMPT_RESOLVER.bind(resolver),
            PROMPT_SKILLS.bind(PersonPromptSkills()),
        ),
    )


STUDIO = FeatureModule(
    name="studio",
    build=build,
    models=(*PLATFORM_MODELS, *PERSON_MODELS),
    events=STUDIO_EVENTS,
    settings=(StudioSettings,),
    agent_tools=STUDIO_TOOLS,
    account_data=(ACCOUNT_DATA,),
)
