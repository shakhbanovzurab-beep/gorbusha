"""Leo's system map covers every toolset and tool the composition offers, and names My products."""

import re
import uuid

from gorbusha.composition.features import FEATURES
from gorbusha.features.agent.application.tool_registry import wire_name
from gorbusha.features.agent.domain.routing import CORE, RouteFacts, ToolsetFacts, route
from gorbusha.features.agent.domain.system_map_areas import SYSTEM_AREAS
from gorbusha.features.agent.infrastructure.policy import POLICY
from gorbusha.features.agent.infrastructure.system_map import SYSTEM_MAP, system_map_text
from tests.features.agent.turn_bench import TurnBench

WIRE_TOOL = re.compile(r"\b[a-z][a-z0-9_]*__[a-z][a-z0-9_]*\b")


def test_the_system_map_covers_every_toolset_and_key_tool_of_the_composition() -> None:
    specs = [spec for feature in FEATURES for spec in feature.agent_tools]
    toolsets = {spec.toolset for spec in specs}
    names = {wire_name(spec.name) for spec in specs}
    mapped_toolsets = {name for area in SYSTEM_AREAS for name in area.toolsets}
    mapped_tools = {name for area in SYSTEM_AREAS for name in area.tools}

    assert mapped_toolsets == toolsets
    assert mapped_tools <= names
    assert system_map_text(toolsets) == SYSTEM_MAP
    assert "- My products /store/my-products:" in SYSTEM_MAP
    assert "inventory__delete_category" in SYSTEM_MAP
    assert "core__ask_user" in SYSTEM_MAP
    assert "product categories can mean" in SYSTEM_MAP


def test_the_policy_and_system_map_name_tools_only_by_their_wire_names() -> None:
    specs = [spec for feature in FEATURES for spec in feature.agent_tools]
    wire_names = {wire_name(spec.name) for spec in specs}
    mentioned = set(WIRE_TOOL.findall(POLICY)) | set(WIRE_TOOL.findall(SYSTEM_MAP))
    text = f"{POLICY}\n{SYSTEM_MAP}"
    dotted = sorted(spec.name for spec in specs if spec.name in text)

    assert mentioned <= wire_names
    assert not dotted


def test_a_page_surface_does_not_offer_unrelated_reads_for_scanning() -> None:
    facts = RouteFacts(
        toolsets=(
            ToolsetFacts(CORE, 800),
            ToolsetFacts("inventory", 1_200),
            ToolsetFacts("analytics", 900),
            ToolsetFacts("tasks", 1_000),
            ToolsetFacts("notes", 1_000),
        ),
        surface=frozenset({"inventory", "analytics"}),
        cap=10_000,
    )

    found = route(facts)

    assert found.selected == (CORE, "inventory", "analytics")
    assert "tasks" not in found.selected + found.reading
    assert "notes" not in found.selected + found.reading


async def test_the_system_head_carries_the_map(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)

    await turn_bench.ask(person, thread, "Hi")

    head = turn_bench.model.calls[0].messages[0]
    text = "".join(getattr(part, "text", "") for part in head.parts)
    assert "Gorbusha system map." in text
    assert "My products /store/my-products" in text
    assert "Never guess or search unrelated spaces." in text
