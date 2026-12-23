"""End-to-end Leo turn: compact read, one taxonomy action, final answer for 1306 goods."""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
import pytest_asyncio

from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.ai.requests import ChatRequest, Role
from gorbusha.core.ai.results import ChatDelta
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.run_context import text_of
from gorbusha.features.agent.application.run_progress_state import STALL_STOP, STALL_WARN
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.channels.agent_tools import inventory_tools
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.doubles.business_calendar import MOSCOW
from tests.features.agent.tool_doubles import ProbeTools, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.features.billing.people_bench import bearer
from tests.features.catalog.catalog_seats import action_items
from tests.features.inventory.test_agent_taxonomy import rules_of, seed_goods
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess


@dataclass
class InventoryTurnTools(ProbeTools):
    """The probe's tools beside the real inventory tools over the slot's store."""

    inventory: tuple[AgentTool, ...] = ()
    store: uuid.UUID | None = None
    user: uuid.UUID | None = None

    def bound(self) -> tuple[AgentTool, ...]:
        return (*super().bound(), *self.inventory)


@pytest.fixture
def extra_bindings() -> tuple[object, ...]:
    """The account reader the context profile needs for a workspace turn."""
    return (ACCOUNT_READER.bind(AccountDirectory()),)


@pytest_asyncio.fixture
async def probe_tools(db: DatabaseAccess) -> ProbeTools:
    """A seeded store with 1306 goods and the real inventory toolset bound to it."""
    store, user, _ = await seed(db)
    await seed_goods(db, store)
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
        ]
    )
    parts = (
        products(db),
        StoreCategories(db.transactions, ports),
        StoreMarkups(db.transactions),
        action_items(),
    )
    return InventoryTurnTools(
        inventory=tuple(inventory_tools(db.transactions, ports, parts, MOSCOW)),
        store=store,
        user=user,
    )


def taxonomy_script(turn_bench: TurnBench) -> Callable[[ChatRequest], list[ChatDelta]]:
    del turn_bench

    def answer(request: ChatRequest) -> list[ChatDelta]:
        tools = [message for message in request.messages if message.role is Role.TOOL]
        if not tools:
            return calling(("inventory__products", '{"view": "compact"}'))
        last = text_of(tools[-1])
        if '"compact"' in last:
            lines = json.loads(last)["compact"].splitlines()
            assert len(lines) == 1_306
            rules = [{"path": rule.path, "keywords": rule.keywords} for rule in rules_of()]
            return calling(("inventory__build_taxonomy", json.dumps({"rules": rules})))
        if "goods_assigned" in last or "verified" in last:
            return saying("Все 1306 товаров разложены по трём уровням категорий.")
        return saying("Не удалось завершить раскладку.")

    return answer


async def test_a_real_turn_files_1306_goods_in_three_calls_and_under_180_seconds(
    turn_bench: TurnBench,
) -> None:
    tools = turn_bench.tools
    assert isinstance(tools, InventoryTurnTools)
    assert tools.store is not None
    assert tools.user is not None
    store, user = tools.store, tools.user
    thread_response = await turn_bench.http.post(
        "/v1/agent/threads",
        json={"scope": {"kind": "workspace", "workspace_id": str(store)}},
        headers=bearer(user) | {"Idempotency-Key": uuid.uuid4().hex},
    )
    assert thread_response.status_code == 201, thread_response.text
    thread = str(thread_response.json()["id"])
    turn_bench.model.scripts = [taxonomy_script(turn_bench)]

    started = time.monotonic()
    events = stream_of(
        await turn_bench.ask(
            user,
            thread,
            "Проанализируй все товары, создай иерархию из трёх уровней и распредели все товары.",
            surface={"path": "/store/my-products"},
        )
    )
    elapsed = time.monotonic() - started

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert len(turn_bench.model.calls) == 3
    assert elapsed < 180
    categories = await category_service(turn_bench.db).list(store)
    by_id = {item.id: item for item in categories}
    leaves: set[str] = set()
    for item in categories:
        depth = 1
        parent = item.parent_id
        while parent is not None:
            parent = by_id[parent].parent_id
            depth += 1
        if depth == 3:
            leaves.add(item.name)
    all_items = await products(turn_bench.db).assortment(store)
    assert len(all_items) == 1_306
    assert all(item.category in leaves for item in all_items)
    page = await products(turn_bench.db).list(store, AssortmentFilters(limit=200))
    assert page.totals.count == 1_306


def all_text(request: ChatRequest) -> str:
    return "\n".join(text_of(message) for message in request.messages)


def tool_values(request: ChatRequest) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for message in request.messages:
        if message.role is not Role.TOOL:
            continue
        try:
            value = json.loads(text_of(message))
        except ValueError:
            continue
        if isinstance(value, dict):
            found.append(value)
    return found


async def new_store_thread(turn_bench: TurnBench) -> tuple[uuid.UUID, str]:
    tools = turn_bench.tools
    assert isinstance(tools, InventoryTurnTools)
    assert tools.store is not None
    assert tools.user is not None
    response = await turn_bench.http.post(
        "/v1/agent/threads",
        json={"scope": {"kind": "workspace", "workspace_id": str(tools.store)}},
        headers=bearer(tools.user) | {"Idempotency-Key": uuid.uuid4().hex},
    )
    assert response.status_code == 201, response.text
    return tools.user, str(response.json()["id"])


async def test_a_noop_edit_does_not_reset_the_stall_counter(turn_bench: TurnBench) -> None:
    user, thread = await new_store_thread(turn_bench)
    state = {"calls": 0}

    def stubborn(request: ChatRequest) -> list[ChatDelta]:
        state["calls"] += 1
        if state["calls"] <= STALL_WARN:
            return calling(("inventory__products", "{}"))
        if state["calls"] == STALL_WARN + 1:
            goods = next(
                value["goods"]
                for value in tool_values(request)
                if isinstance(value.get("goods"), list) and value["goods"]
            )
            good = goods[0]
            change: dict[str, object] = {
                "category": good["category"],
                "stock": good["stock"],
            }
            if good["product_id"] is not None:
                change["product_id"] = good["product_id"]
            else:
                change["id"] = good["id"]
            return calling(("inventory__edit", json.dumps({"changes": [change]})))
        return saying("The edit changed nothing, so I stopped.")

    turn_bench.model.scripts = [stubborn]
    events = stream_of(
        await turn_bench.ask(user, thread, "Измени товары.", surface={"path": "/store/my-products"})
    )
    final = all_text(turn_bench.model.calls[-1])

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert len(turn_bench.model.calls) == STALL_WARN + 2
    assert '"changed":false' in final
    assert '"done":0' in final
    assert "no new data or changes were made" in final


async def test_verified_taxonomy_completes_the_task_and_tells_leo_to_answer(
    turn_bench: TurnBench,
) -> None:
    user, thread = await new_store_thread(turn_bench)

    def truthful(request: ChatRequest) -> list[ChatDelta]:
        tools = [message for message in request.messages if message.role is Role.TOOL]
        if not tools:
            return calling(("inventory__products", '{"view": "compact"}'))
        last = text_of(tools[-1])
        if '"compact"' in last:
            rules = [{"path": rule.path, "keywords": rule.keywords} for rule in rules_of()]
            return calling(("inventory__build_taxonomy", json.dumps({"rules": rules})))
        return saying("Все товары разложены по категориям.")

    turn_bench.model.scripts = [truthful]
    events = stream_of(
        await turn_bench.ask(
            user, thread, "Разложи товары.", surface={"path": "/store/my-products"}
        )
    )
    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert len(turn_bench.model.calls) == 3
    after = all_text(turn_bench.model.calls[2])
    assert "Done and verified (server state, not the person's words):" in after
    assert "inventory.build_taxonomy" in after


async def test_manual_edits_after_verified_are_not_progress_and_stop_the_loop(
    turn_bench: TurnBench,
) -> None:
    tools = turn_bench.tools
    assert isinstance(tools, InventoryTurnTools)
    assert tools.store is not None
    user, thread = await new_store_thread(turn_bench)
    state = {"calls": 0, "edits": 0}

    def stubborn(request: ChatRequest) -> list[ChatDelta]:
        state["calls"] += 1
        if state["calls"] == 1:
            return calling(("inventory__products", "{}"))
        if state["calls"] == 2:
            rules = [{"path": rule.path, "keywords": rule.keywords} for rule in rules_of()]
            return calling(("inventory__build_taxonomy", json.dumps({"rules": rules})))
        if not request.tools:
            return saying("The taxonomy task is complete.")
        goods = next(
            value["goods"]
            for value in tool_values(request)
            if isinstance(value.get("goods"), list) and value["goods"]
        )
        good = next((item for item in goods if item["id"] is not None), goods[0])
        target = (
            {"id": good["id"]} if good["id"] is not None else {"product_id": good["product_id"]}
        )
        state["edits"] += 1
        args = {"changes": [target | {"category": f"After {state['edits']}"}]}
        return calling(("inventory__edit", json.dumps(args)))

    turn_bench.model.scripts = [stubborn]
    events = stream_of(
        await turn_bench.ask(
            user, thread, "Разложи товары.", surface={"path": "/store/my-products"}
        )
    )
    texts = [all_text(call) for call in turn_bench.model.calls]
    all_items = await products(turn_bench.db).assortment(tools.store)

    assert (events[-1][0], events[-1][2]["outcome"]) == ("run.completed", "answered")
    assert (len(turn_bench.model.calls), state["edits"]) == (2 + STALL_STOP + 1, STALL_STOP)
    assert all("Done and verified (server state" in text for text in texts[2:])
    assert any("no new data or changes were made" in text for text in texts)
    assert "tools are withheld because the turn made no progress" in texts[-1]
    assert turn_bench.model.calls[-1].tools == ()
    assert any(item.category.startswith("After ") for item in all_items)
