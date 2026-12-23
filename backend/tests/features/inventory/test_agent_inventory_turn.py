"""A long inventory turn pages every good and edits every batch under context compaction."""

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, Preview, ToolResult
from gorbusha.core.ai.requests import ChatRequest, Role
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application.run_context import text_of
from gorbusha.features.agent.domain.run_compaction import request_tokens
from gorbusha.features.agent.infrastructure.prompts import CONTEXT_COMPACTED
from gorbusha.features.inventory.channels.agent_category_specs import (
    CATEGORIES,
    Categories,
    CategorySummary,
    ListCategories,
)
from gorbusha.features.inventory.channels.agent_goods_specs import GOODS, Good, Goods, ListGoods
from gorbusha.features.inventory.channels.agent_specs import (
    EDIT,
    Changed,
    EditGoods,
)
from gorbusha.features.inventory.channels.agent_words import CHANGE_WORDING
from tests.features.agent.tool_doubles import ProbeTools, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of


@dataclass
class InventoryState:
    """The in-memory store the inventory handlers read and change."""

    categories: tuple[str, ...]
    goods: list[Good]
    products_calls: int = 0
    edits: int = 0


@dataclass
class InventoryTurnTools(ProbeTools):
    """The probe's tools beside the store's real inventory schemas in memory."""

    inventory: tuple[AgentTool, ...] = ()
    state: InventoryState | None = None

    def bound(self) -> tuple[AgentTool, ...]:
        """The probe's tools and the inventory toolset."""
        return (*super().bound(), *self.inventory)


def _goods(total: int) -> list[Good]:
    return [
        Good(
            id=None,
            product_id=uuid.uuid4(),
            sku=f"G-{index:04d}",
            name=f"Good {index}",
            supplier="Supplier",
            source="bought on the platform",
            category="",
            purchase_price=Decimal("100"),
            retail_price=None,
            stock=1,
            sold_all_time=0,
        )
        for index in range(total)
    ]


def _tools(state: InventoryState) -> tuple[AgentTool, ...]:
    async def categories(arguments: ListCategories, context: ToolContext) -> ToolResult[Categories]:
        del arguments, context
        summaries = [CategorySummary(name=name, parent=None, goods=0) for name in state.categories]
        return ToolResult(
            Categories(
                categories=summaries,
                uncategorized=sum(1 for good in state.goods if not good.category),
                total=len(state.goods),
            )
        )

    async def products(arguments: ListGoods, context: ToolContext) -> ToolResult[Goods]:
        del context
        state.products_calls += 1
        start = int(arguments.cursor) if arguments.cursor is not None else 0
        page = state.goods[start : start + arguments.limit]
        end = start + len(page)
        return ToolResult(
            Goods(
                goods=page,
                total=len(state.goods),
                units=0,
                purchase_value=Decimal(0),
                retail_value=Decimal(0),
                next_cursor=str(end) if end < len(state.goods) else None,
                default_markup_kind="percent",
                default_markup_value=Decimal("0"),
            )
        )

    async def plan(arguments: EditGoods, context: ToolContext) -> PlannedEffect:
        del context
        changes: list[JsonValue] = [
            cast("JsonValue", change.model_dump(mode="json")) for change in arguments.changes or []
        ]
        targets = tuple(str(change.product_id or change.id) for change in arguments.changes or [])
        return PlannedEffect(targets=targets, data={"changes": changes})

    async def preview(planned: PlannedEffect, context: ToolContext) -> Preview:
        del planned, context
        return Preview(CHANGE_WORDING.key, {"action": "edit", "count": 1, "lines": ""})

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[Changed]:
        del context, key
        raw = planned.data.get("changes")
        changes: list[dict[str, Any]] = (
            [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []
        )
        by_product = {str(good.product_id): good for good in state.goods}
        done = 0
        for change in changes:
            good = by_product.get(str(change.get("product_id")))
            category = change.get("category")
            if good is not None and isinstance(category, str):
                good.category = category
                done += 1
        state.edits += 1
        return ToolResult(Changed(done=done, refused=[]))

    return (
        ReadTool(CATEGORIES, categories),
        ReadTool(GOODS, products),
        WriteTool(EDIT, plan, preview, execute),
    )


@pytest.fixture
def probe_tools() -> ProbeTools:
    """The probe's tools with the store inventory toolset."""
    state = InventoryState(
        categories=tuple(f"Category {index:02d}" for index in range(87)),
        goods=_goods(50),
    )
    return InventoryTurnTools(inventory=_tools(state), state=state)


def _model() -> Callable[[ChatRequest], list[ChatDelta]]:
    state: dict[str, str | None] = {"cursor": None}
    editing = [False]

    def answer(request: ChatRequest) -> list[ChatDelta]:
        if editing[0]:
            editing[0] = False
            cursor = state["cursor"]
            state["cursor"] = None
            if cursor is None:
                return saying("All goods sorted.")
            return calling(("inventory__products", json.dumps({"limit": 10, "cursor": cursor})))
        messages = [message for message in request.messages if message.role is Role.TOOL]
        if not messages:
            return calling(("inventory__categories", "{}"))
        try:
            value = json.loads(text_of(messages[-1]))
        except ValueError:
            value = None
        if isinstance(value, dict) and "categories" in value:
            return calling(("inventory__products", json.dumps({"limit": 10})))
        if isinstance(value, dict) and "goods" in value:
            state["cursor"] = value.get("next_cursor")
            goods = [item for item in value["goods"] if isinstance(item, dict)]
            changes: list[JsonValue] = [
                {
                    "product_id": str(item["product_id"]),
                    "category": f"Category {index % 87:02d}",
                }
                for index, item in enumerate(goods)
            ]
            editing[0] = True
            return calling(("inventory__edit", json.dumps({"changes": changes})))
        return saying("Finished.")

    return answer


async def test_a_long_inventory_turn_pages_and_edits_every_batch(
    turn_bench: TurnBench,
) -> None:
    tools = turn_bench.tools
    assert isinstance(tools, InventoryTurnTools)
    state = tools.state
    assert state is not None
    assert not any(good.category for good in state.goods)
    person = uuid.uuid4()
    measured = await turn_bench.thread(person)
    await turn_bench.ask(person, measured, "Measure.")
    base = request_tokens(turn_bench.model.calls[-1])
    limit = int((base + 2_500) / 0.95) + 1
    engine = turn_bench.queue.engine
    assert engine is not None
    engine._parts = replace(engine._parts, context_tokens=limit)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [_model()]
    thread = await turn_bench.thread(person)

    events = stream_of(
        await turn_bench.ask(
            person,
            thread,
            "Sort all goods across all categories.",
            surface={"path": "/store/my-products"},
        )
    )

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert state.products_calls == 5
    assert state.edits == 5
    assert all(good.category.startswith("Category ") for good in state.goods)
    assert {good.category for good in state.goods} == {
        f"Category {index:02d}" for index in range(10)
    }
    seen = "\n".join(
        text_of(message) for call in turn_bench.model.calls for message in call.messages
    )
    assert CONTEXT_COMPACTED in seen
    assert not any(
        "duplicate_call" in text
        for call in turn_bench.model.calls
        for message in call.messages
        if message.role is Role.TOOL
        for text in [text_of(message)]
    )
