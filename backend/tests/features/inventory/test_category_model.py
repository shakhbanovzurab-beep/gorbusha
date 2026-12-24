"""The model's call about doubtful goods: what is asked and which answers count (ADR 0128)."""

import json
import uuid
from typing import cast

import pytest

from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute, PlatformAccount, Provider
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import ChatRequest, TextPart
from gorbusha.core.ai.results import ChatResult, Usage
from gorbusha.features.inventory.infrastructure.category_model import (
    FEATURE,
    AskedGood,
    CategoryAnswerError,
    CategoryModel,
    CategoryModelError,
    OfferedCategory,
)

ROUTE = ModelRoute(ModelRef(Provider.OPENROUTER, "deepseek/deepseek-v4-flash"))
SALE, PHONES = OfferedCategory(uuid.uuid4(), "Sale"), OfferedCategory(uuid.uuid4(), "A > Phones")
GOODS = (AskedGood("one", "iPhone 18", "Apple", ("Phones",)), AskedGood("two", "Box"))


class Port:
    """The model port that answers one text."""

    def __init__(self, text: str, finish: str = "stop") -> None:
        self.text, self.finish = text, finish
        self.calls: list[tuple[CallContext, ChatRequest]] = []

    async def chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> ChatResult:
        self.calls.append((context, request))
        return ChatResult(self.text, (), self.finish, route.primary, Usage(10, 0, 10))


def model_of(port: Port, route: ModelRoute | None = ROUTE) -> CategoryModel:
    async def routes() -> ModelRoute | None:
        return route

    return CategoryModel(cast("AiProviders", port), routes)


async def test_the_answer_names_only_offered_categories() -> None:
    placements = [
        {"good": 1, "category": 2},
        {"good": 2, "category": 7},
        {"good": 9, "category": 1},
    ]
    port = Port(f"```json\n{json.dumps({'placements': placements})}\n```")
    assert await model_of(port).choose((SALE, PHONES), GOODS) == {"one": PHONES.id}
    context, request = port.calls[0]
    assert (context.feature, context.platform_account) == (FEATURE, PlatformAccount.PRICE_IMPORT)
    assert request.zero_retention
    part = request.messages[1].parts[0]
    assert isinstance(part, TextPart)
    assert json.loads(part.text)["goods"][0] == {
        "id": 1, "name": "iPhone 18", "brand": "Apple", "supplier_groups": ["Phones"],
    }  # fmt: skip


async def test_no_fitting_category_is_an_answer() -> None:
    port = Port('{"placements": [{"good": 2, "category": null}]}')
    assert await model_of(port).choose((SALE,), GOODS) == {"two": None}


@pytest.mark.parametrize(("text", "finish"), [("sorry", "stop"), ('{"placements": []}', "length")])
async def test_an_unusable_answer_is_told_from_a_missing_model(text: str, finish: str) -> None:
    with pytest.raises(CategoryAnswerError):
        await model_of(Port(text, finish)).choose((SALE,), GOODS)
    port = Port(text)
    with pytest.raises(CategoryModelError, match="no_model_configured"):
        await model_of(port, None).choose((SALE,), GOODS)
    assert port.calls == []
