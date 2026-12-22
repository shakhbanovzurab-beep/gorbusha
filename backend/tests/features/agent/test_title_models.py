"""Who names a thread: the model Leo answers the person with, so a change in Settings > Leo or of
the operator's default changes it, and the utility model only when Leo's gives no title."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.calls import CallClass, CallContext, ModelRef, ModelRoute, Provider
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort
from gorbusha.core.ai.results import ChatResult, Usage
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.after_turn import ThreadTask
from gorbusha.features.agent.application.preferences import AgentPreferences
from gorbusha.features.agent.application.thread_care import ThreadCare
from gorbusha.features.agent.application.title_models import TitleModels
from gorbusha.features.agent.domain.operator import OPERATOR_ID
from gorbusha.features.billing.contracts import ENTITLEMENTS, TOKEN_ALLOWANCE, TokenRoute
from gorbusha.features.identity.contracts import CONSENT_READER, Principal
from gorbusha.features.studio.contracts import (
    MODEL_ROUTES,
    ModelCapability,
    ModelRole,
    ModelRoleUnconfiguredError,
    ResolvedRoute,
    RoutePerson,
    Tier,
    TokenLimitError,
)
from tests.features.agent.test_studio_turns import Plans
from tests.features.agent.turn_bench import TurnBench
from tests.features.agent.turn_doubles import Terms
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess


def route_to(model: str) -> ModelRoute:
    """A route of one model whose own reasoning is on, as Leo's may be."""
    return ModelRoute(ModelRef(Provider.OPENROUTER, model), reasoning=ReasoningEffort.HIGH)


STANDARD, UTILITY = route_to("probe/standard"), route_to("probe/utility")


@dataclass
class Studio:
    """Studio: the person's choice, else the operator's default; or its refusal."""

    default: str = "probe/default"
    refusal: AppError | None = None

    async def route(
        self,
        session: AsyncSession,
        person: RoutePerson,
        role: ModelRole,
        chosen: str | None = None,
        needs: frozenset[ModelCapability] = frozenset(),
    ) -> ResolvedRoute:
        """The route of Leo's role."""
        del session, person, needs
        assert role is ModelRole.LEO
        if self.refusal is not None:
            raise self.refusal
        frontier = chosen is not None
        return ResolvedRoute(
            model_id=chosen or self.default,
            route=route_to(chosen or self.default),
            tier=Tier.FRONTIER if frontier else Tier.STANDARD,
            call_class=CallClass.EXPENSIVE if frontier else CallClass.STANDARD,
            temperature=None,
            max_tokens=4_096,
            reasoning=True,
            token_route=TokenRoute.WITHIN_ALLOWANCE,
        )

    async def platform_route(self, role: ModelRole) -> ModelRoute:
        """No platform role names a thread."""
        raise ModelRoleUnconfiguredError(role)


@dataclass
class Anything:
    """Every model may be chosen."""

    async def offers(self, principal: Principal, model_id: str) -> bool:
        """Always."""
        del principal, model_id
        return True


@dataclass
class Models:
    """Models that answer by name: a title, a cut answer or a failure; and what they were asked."""

    answers: dict[str, tuple[str, str] | None] = field(default_factory=dict)
    asked: list[tuple[str, CallClass, ReasoningEffort | None]] = field(default_factory=list)

    async def chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> ChatResult:
        """The named model's answer."""
        model = route.primary.model
        self.asked.append((model, context.call_class, request.reasoning))
        answer = self.answers.get(model, (f"Named by {model}", "stop"))
        if answer is None:
            raise AiCallError(AiFailure.MODEL_UNAVAILABLE)
        return ChatResult(answer[0], (), answer[1], route.primary, Usage())


def titles_of(db: DatabaseAccess, studio: Studio) -> tuple[PortDirectory, TitleModels]:
    """The resolver over the studio double."""
    ports, terms = PortDirectory(), Terms()
    ports.install(
        [
            MODEL_ROUTES.bind(studio),
            ENTITLEMENTS.bind(Plans()),
            TOKEN_ALLOWANCE.bind(terms),
            CONSENT_READER.bind(terms),
        ]
    )
    return ports, TitleModels((ports, db.transactions), standard=STANDARD, utility=UTILITY)


async def asked_of(titles: TitleModels, person: uuid.UUID) -> list[str]:
    """The models asked for the person's title, in order."""
    calls = await titles.calls(ThreadTask(user_id=person, thread_id=uuid.uuid4()))
    return [call.route.primary.model for call in calls]


async def test_a_change_of_leo_s_model_changes_who_names_the_threads(db: DatabaseAccess) -> None:
    studio, me = Studio(), Principal(uuid.uuid4(), 0)
    _, titles = titles_of(db, studio)
    preferences = AgentPreferences(db.transactions, Anything())

    by_default = await asked_of(titles, me.user_id)
    studio.default = "probe/new-default"
    by_new_default = await asked_of(titles, me.user_id)
    await preferences.change(me, {"leo_model": "probe/chosen"})
    by_choice = await asked_of(titles, me.user_id)
    of_another = await asked_of(titles, uuid.uuid4())

    assert by_default == ["probe/default", "probe/utility"]
    assert by_new_default == ["probe/new-default", "probe/utility"]
    assert by_choice == ["probe/chosen", "probe/utility"]
    assert of_another == ["probe/new-default", "probe/utility"]


@pytest.mark.parametrize(
    ("refusal", "models"),
    [
        (lambda: ModelRoleUnconfiguredError(ModelRole.LEO), ["probe/standard", "probe/utility"]),
        (lambda: TokenLimitError("standard_daily_tokens"), ["probe/utility"]),
    ],
)
async def test_without_studio_s_route_the_standard_or_the_utility_model_answers(
    db: DatabaseAccess, refusal: Callable[[], AppError], models: list[str]
) -> None:
    _, titles = titles_of(db, Studio(refusal=refusal()))

    assert await asked_of(titles, uuid.uuid4()) == models


async def test_the_operator_s_threads_follow_the_standard_route(db: DatabaseAccess) -> None:
    _, titles = titles_of(db, Studio())

    assert await asked_of(titles, OPERATOR_ID) == ["probe/standard", "probe/utility"]


async def test_one_model_in_both_places_is_asked_once(db: DatabaseAccess) -> None:
    _, titles = titles_of(db, Studio(default="probe/utility"))

    assert await asked_of(titles, uuid.uuid4()) == ["probe/utility"]


@pytest.mark.parametrize(
    ("answer", "title", "asked"),
    [
        (("Vector databases", "stop"), "Vector databases", 1),
        (("Vector data", "length"), "Named by probe/utility", 2),
        (None, "Named by probe/utility", 2),
    ],
)
async def test_leo_s_model_names_the_thread_without_reasoning(
    turn_bench: TurnBench, answer: tuple[str, str] | None, title: str, asked: int
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    await turn_bench.ask(person, thread, "What is a vector database?")
    db = turn_bench.db
    await AgentPreferences(db.transactions, Anything()).change(
        Principal(person, 0), {"leo_model": "probe/chosen"}
    )
    ports, titles = titles_of(db, Studio())
    models = Models({"probe/chosen": answer})

    await ThreadCare(db.transactions, (models, UTILITY), ports, titles).title(
        ThreadTask(user_id=person, thread_id=uuid.UUID(thread))
    )
    [row] = await fetch_rows(
        turn_bench.connection,
        "SELECT title, title_source FROM agent_threads WHERE id = %s",
        (uuid.UUID(thread),),
    )

    assert (row["title"], row["title_source"]) == (title, "model")
    assert (
        models.asked
        == [
            ("probe/chosen", CallClass.EXPENSIVE, ReasoningEffort.NONE),
            ("probe/utility", CallClass.STANDARD, ReasoningEffort.NONE),
        ][:asked]
    )
