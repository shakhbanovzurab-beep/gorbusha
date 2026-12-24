"""The model that files the goods whose names the rules could not settle (ADR 0128).

The call goes through the platform's model port under the feature `inventory.supply_categories`
and is paid by the same platform account as reading price lists. The answer is data: ids that
were not offered are dropped here, and the caller checks the rest against the good's own facts.
"""

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError

from gorbusha.core.ai.calls import CallClass, CallContext, CallOrigin, ModelRoute, PlatformAccount
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import (
    ChatMessage,
    ChatRequest,
    ReasoningEffort,
    ResponseSchema,
    Role,
    TextPart,
)
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.inventory.infrastructure.category_prompt import (
    SCHEMA_NAME,
    SYSTEM_PROMPT,
    placement_schema,
)

FEATURE: Final = "inventory.supply_categories"
DEADLINE: Final = timedelta(seconds=90)
MAX_OUTPUT_TOKENS: Final = 4_000
type RouteSource = Callable[[], Awaitable[ModelRoute | None]]


class CategoryModelError(RuntimeError):
    """The model gave no usable answer; the reason is a closed code."""


class CategoryAnswerError(CategoryModelError):
    """The model did answer, and the answer cannot be used: asking again would only cost."""


@dataclass(frozen=True, slots=True)
class OfferedCategory:
    """One category the model may choose."""

    id: UUID
    path: str
    examples: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AskedGood:
    """One model of goods to file, by one of its names."""

    model: str
    name: str
    brand: str = ""
    groups: tuple[str, ...] = ()


class _Placement(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    good: int
    category: int | None


class _Answer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    placements: list[_Placement]


class CategoryModel:
    """Asks where the goods belong among the store's own categories."""

    def __init__(self, ai: AiProviders, routes: RouteSource) -> None:
        self._ai = ai
        self._routes = routes

    async def choose(
        self, categories: Sequence[OfferedCategory], goods: Sequence[AskedGood]
    ) -> Mapping[str, UUID | None]:
        """The category of each answered good; one the model left out is absent."""
        route = await self._routes()
        if route is None:
            message = "no_model_configured"
            raise CategoryModelError(message)
        request = ChatRequest(
            messages=(
                ChatMessage(Role.SYSTEM, (TextPart(SYSTEM_PROMPT),)),
                ChatMessage(Role.USER, (TextPart(_question(categories, goods)),)),
            ),
            max_output_tokens=MAX_OUTPUT_TOKENS,
            temperature=0.0,
            reasoning=ReasoningEffort.MINIMAL,
            response_schema=ResponseSchema(SCHEMA_NAME, placement_schema()),
            zero_retention=True,
        )
        context = CallContext(
            effect_key=f"{FEATURE}:{new_id()}",
            feature=FEATURE,
            call_class=CallClass.STANDARD,
            origin=CallOrigin.BACKGROUND,
            platform_account=PlatformAccount.PRICE_IMPORT,
            # Названия товаров и категорий — коммерческие данные, не персональные.
            cross_border_consent=True,
            deadline=DEADLINE,
        )
        result = await self._ai.chat(context, route, request)
        if result.finish_reason == "length":
            message = "answer_truncated"
            raise CategoryAnswerError(message)
        return _read(result.text, categories, goods)


def _question(categories: Sequence[OfferedCategory], goods: Sequence[AskedGood]) -> str:
    """The goods and the categories with short ids: a UUID costs more tokens than a name."""
    data = {
        "categories": [
            {"id": number, "path": item.path}
            | ({"examples": list(item.examples)} if item.examples else {})
            for number, item in enumerate(categories, start=1)
        ],
        "goods": [
            {"id": number, "name": item.name}
            | ({"brand": item.brand} if item.brand else {})
            | ({"supplier_groups": list(item.groups)} if item.groups else {})
            for number, item in enumerate(goods, start=1)
        ],
    }
    return json.dumps(data, ensure_ascii=False)


def _read(
    text: str, categories: Sequence[OfferedCategory], goods: Sequence[AskedGood]
) -> dict[str, UUID | None]:
    start, end = text.find("{"), text.rfind("}")
    try:
        answer = _Answer.model_validate_json(text[start : end + 1])
    except ValidationError as error:
        message = "invalid_answer"
        raise CategoryAnswerError(message) from error
    chosen: dict[str, UUID | None] = {}
    for item in answer.placements:
        if not 1 <= item.good <= len(goods):
            continue
        if item.category is None:
            chosen[goods[item.good - 1].model] = None
        elif 1 <= item.category <= len(categories):
            chosen[goods[item.good - 1].model] = categories[item.category - 1].id
    return chosen
