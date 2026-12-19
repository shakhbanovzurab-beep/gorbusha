"""End-to-end Leo turn: compact read, one taxonomy action, final answer for 1306 goods."""

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import pytest
import pytest_asyncio

from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.ai.requests import ChatRequest, Role
from gorbusha.core.ai.results import ChatDelta
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.run_context import text_of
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
        inventory=tuple(inventory_tools(db.transactions, ports, parts)),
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
