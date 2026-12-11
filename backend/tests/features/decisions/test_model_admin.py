"""The operator chooses the decisions model: pinned, listed for decisions, keeping nothing."""

from datetime import timedelta
from http import HTTPStatus

import httpx
import pytest
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.ai.adapters.openrouter import OPENROUTER_API
from gorbusha.core.ai.listing import OpenRouterModels
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.decisions.application.model_admin import DecisionModelAdmin
from gorbusha.features.decisions.infrastructure.model_choice import DecisionModelChoice
from gorbusha.features.decisions.infrastructure.provider_terms import ProviderTerms
from tests.doubles.openrouter import ScriptedOpenRouter
from tests.harness.database_access import DatabaseAccess

PINNED = "typesafe/jev-1.13"
OTHER = "liquid/d1.3-ultra"
LEAKY = "maker/keeps-prompts"


def listed(*ids: str) -> httpx.Response:
    """OpenRouter's list with these decisions models and one chat model."""
    entries = [
        {
            "id": model_id,
            "name": model_id.split("/")[-1],
            "context_length": 32_000,
            "architecture": {"input_modalities": ["text"], "output_modalities": ["decisions"]},
        }
        for model_id in ids
    ]
    chat = {
        "id": "maker/chat", "name": "chat", "context_length": 32_000,
        "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
    }  # fmt: skip
    return httpx.Response(200, json={"data": [*entries, chat]})


def admin(
    db: DatabaseAccess, valkey: Redis, keeps: dict[str, tuple[str, ...] | None]
) -> DecisionModelAdmin:
    """The admin over the slot: OpenRouter lists OTHER and LEAKY; `keeps` answers retention."""
    openrouter = ScriptedOpenRouter()
    for _ in range(3):
        openrouter.answer("models", listed(OTHER, LEAKY, f"{OTHER}-latest"))
    models = OpenRouterModels(openrouter.client(), OPENROUTER_API, ttl=timedelta(0))
    choice = DecisionModelChoice(db.transactions, PINNED)
    terms = ProviderTerms(valkey, choice.current, CollectorRegistry())

    async def zero_retention_of(model: str) -> tuple[str, ...] | None:
        return keeps.get(model)

    return DecisionModelAdmin(choice, terms, models, zero_retention_of)


async def test_a_model_that_keeps_nothing_is_put_in_force(
    db: DatabaseAccess, valkey: Redis
) -> None:
    operator = admin(db, valkey, {OTHER: ("liquid/zdr",)})

    before = await operator.state()
    after = await operator.choose(OTHER)
    later = await DecisionModelChoice(db.transactions, PINNED).current()

    assert before.model == PINNED
    assert (after.model, after.zero_retention) == (OTHER, True)
    assert later == OTHER
    assert [model.id for model in await operator.models()] == [OTHER, LEAKY]


@pytest.mark.parametrize(
    "case",
    [
        (LEAKY, "decisions_model_not_zdr", HTTPStatus.UNPROCESSABLE_CONTENT),
        (f"{OTHER}-latest", "decisions_model_not_pinned", HTTPStatus.UNPROCESSABLE_CONTENT),
        ("maker/chat", "decisions_model_not_listed", HTTPStatus.UNPROCESSABLE_CONTENT),
        (OTHER, "openrouter_unreachable", HTTPStatus.SERVICE_UNAVAILABLE),
    ],
)
async def test_a_model_that_cannot_decide_is_refused_and_jev_stays(
    db: DatabaseAccess, valkey: Redis, case: tuple[str, str, HTTPStatus]
) -> None:
    model, code, status = case
    operator = admin(db, valkey, {LEAKY: (), OTHER: None})

    with pytest.raises(AppError) as refused:
        await operator.choose(model)

    assert (refused.value.code, refused.value.status) == (code, status)
    assert await DecisionModelChoice(db.transactions, PINNED).current() == PINNED
