"""Controlled Determinism: versions, temperature, seed and a replayable run record (AG-D15)."""

import uuid
from dataclasses import replace
from typing import cast

from gorbusha.core.ai.adapters.openrouter_wire import chat_body
from gorbusha.core.ai.requests import ChatMessage, ChatRequest, Role, TextPart
from gorbusha.features.agent.application.prepared_context import PreparedContext
from gorbusha.features.agent.application.run_context import ContextBuilder
from gorbusha.features.agent.application.tool_registry import ToolRegistry
from gorbusha.features.agent.domain.determinism import (
    POLICY_VERSION,
    TEMPERATURE,
    TOOLS_VERSION,
    WORKFLOW,
    WORKFLOW_VERSION,
    seed_of,
)
from gorbusha.features.agent.infrastructure.policy import POLICY_SHA256, PROMPT_VERSION
from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import TurnBench
from tests.harness.connections import fetch_rows

RUN = (
    "SELECT determinism FROM agent_runs WHERE user_id = %s AND thread_id = %s "
    "ORDER BY started_at DESC LIMIT 1"
)


async def test_a_controlled_turn_records_versions_temperature_seed_and_tools(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.starter._parts = replace(turn_bench.starter._parts, controlled_determinism=True)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [
        calling(("notes__search", '{"query": "x"}')),
        saying("Done."),
    ]

    await turn_bench.ask(person, thread, "Find x.")
    row = (await fetch_rows(turn_bench.connection, RUN, (person, uuid.UUID(thread))))[0]
    record = row["determinism"]
    request = turn_bench.model.calls[0]

    assert request.temperature == TEMPERATURE
    assert request.seed == record["generation"]["seed"]
    assert record["policy"] == POLICY_VERSION
    assert record["prompt_version"] == PROMPT_VERSION
    assert record["workflow"] == WORKFLOW_VERSION
    assert record["tools_version"] == TOOLS_VERSION
    assert record["generation"]["temperature"] == TEMPERATURE
    assert record["tool_sequence"] == ["notes.search"]
    # Кто ответил в каждом раунде: модель маршрута и провайдер агрегатора, когда он назван.
    assert len(record["served"]) == record["rounds"] == 2
    assert all(set(each) == {"model", "upstream"} for each in record["served"])
    assert len(record["prompt_sha256"]) == 64
    assert len(record["tools_sha256"]) == 64
    assert len(record["answer_sha256"]) == 64
    assert record["routing"]["rule"]
    assert record["judges"] == {"router": "rule", "effort": "rule"}


async def test_two_runs_with_the_same_script_repeat_the_tool_order_and_answer(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.starter._parts = replace(turn_bench.starter._parts, controlled_determinism=True)
    turn_bench.model.scripts = [
        calling(("notes__search", '{"query": "x"}')),
        saying("Same answer."),
    ]

    await turn_bench.ask(person, thread, "Find x.")
    first = (await fetch_rows(turn_bench.connection, RUN, (person, uuid.UUID(thread))))[0]
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [
        calling(("notes__search", '{"query": "x"}')),
        saying("Same answer."),
    ]
    await turn_bench.ask(person, thread, "Find x.")
    rows = await fetch_rows(turn_bench.connection, RUN, (person, uuid.UUID(thread)))
    second = rows[0]

    assert first["determinism"]["generation"]["seed"] == second["determinism"]["generation"]["seed"]
    assert first["determinism"]["generation"]["temperature"] == TEMPERATURE
    assert first["determinism"]["tool_sequence"] == second["determinism"]["tool_sequence"]
    assert first["determinism"]["answer_sha256"] == second["determinism"]["answer_sha256"]


def test_the_same_terms_give_the_same_request_and_seed() -> None:
    prepared = PreparedContext(
        "head", [], "volatile", "asked", None,
        temperature=TEMPERATURE, max_output_tokens=123, seed=42,
    )  # fmt: skip
    first, second = ContextBuilder.build(prepared), ContextBuilder.build(prepared)
    body = chat_body("probe/leo", first, stream=False)

    assert first == second
    assert (first.temperature, first.seed, first.max_output_tokens) == (0.0, 42, 123)
    assert (body["temperature"], body["seed"]) == (0.0, 42)
    assert seed_of("same", {"b": 2, "a": 1}) == seed_of("same", {"a": 1, "b": 2})
    assert seed_of("same") != seed_of("other")
    transitions = cast("dict[str, object]", WORKFLOW["transitions"])
    assert transitions["model"] == ("tools", "end")


def test_the_tool_registry_fingerprint_is_stable(turn_bench: TurnBench) -> None:
    first = ToolRegistry(turn_bench.catalog).toolsets().fingerprint()
    second = ToolRegistry(turn_bench.catalog).toolsets().fingerprint()

    assert first == second
    assert len(first) == 64


def test_the_wire_body_carries_no_temperature_when_the_request_has_none() -> None:
    request = ChatRequest(
        messages=(ChatMessage(Role.USER, (TextPart("hello"),)),), max_output_tokens=10
    )
    body = chat_body("probe/leo", request, stream=False)

    assert "temperature" not in body
    assert "seed" not in body


def test_the_wire_body_pins_provider_order_without_hidden_fallbacks() -> None:
    request = ChatRequest(
        messages=(ChatMessage(Role.USER, (TextPart("hello"),)),),
        max_output_tokens=10,
        provider_order=("deepseek", "inferact-vllm/openrouter"),
        zero_retention=True,
    )
    body = chat_body("probe/leo", request, stream=False)

    assert body["provider"] == {
        "order": ["deepseek", "inferact-vllm/openrouter"],
        "allow_fallbacks": False,
        "zdr": True,
        "data_collection": "deny",
    }


# Дайджест текста политики за каждой её версией: правка текста без новой версии не проходит, и
# отчёт детерминизма всегда называет тот текст, по которому шёл ход.
POLICY_DIGESTS = {
    "leo-policy@2026-12-12": "9f8d4d95445d05893f397da71e28e137206e5ca51d46bec4012255a377b5d7a2",
    "leo-policy@2026-12-14": "a8b9c2b02c86a33683ab7b37f42116747ab402ce16fccd47518a9ff38502a496",
    "leo-policy@2026-12-16": "ee66976935f4de4d0c14aa7ad229d2197bd668156e05b4a78de39a650934e5d0",
    "leo-policy@2026-12-16.2": "515a323d9942e730e6e84085c0825778c35268f036789b48f541ec92a27a6546",
    "leo-policy@2026-12-16.3": "3e2bcdc9c537ca9e42e237e5c17962a115cd20ff35c76030c067cf5f316a1a84",
    "leo-policy@2026-12-17.1": "bb61a0740be9581b12c2a562515db5e240cd22c83963a919bb3385f30b4c1f34",
    "leo-policy@2026-12-19.1": "afc1b82709525a3e4e4597a764689a1f1e3ba0a3de60276276407921063fbab6",
    "leo-policy@2026-12-19.2": "8ea78220f13a05aa4c208a3198cf9a16d7658dac277eaa9f562c2ed2c2e81c95",
    "leo-policy@2026-12-19.3": "622dc9e0b0cf6a8d2bfb2d811b88261690fb81ea8bbf5d7489ed3a7dc6acf409",
    "leo-policy@2026-12-20.1": "08a5fe366fe9e40aa22fd345f3e2d70d408ab8cabe109ee41050a05d5627cfdb",
    "leo-policy@2026-12-23.1": "3e4ef5785173a48963a3658965754cddc03fcd7b9f76a239252c3043147c250b",
    # Текст политики прежний: в этой версии сменились заметки хода (ADR 0120).
    "leo-policy@2026-12-23.2": "3e4ef5785173a48963a3658965754cddc03fcd7b9f76a239252c3043147c250b",
    "leo-policy@2026-12-23.3": "b96c68d192e8dea5047f4d539f6dc435dbaef6cbb58dd1e1d4b61cd089ccea32",
    # Политика прежняя: сменились просьба продолжить и инструкция сводки (ADR 0122).
    "leo-policy@2026-12-23.4": "b96c68d192e8dea5047f4d539f6dc435dbaef6cbb58dd1e1d4b61cd089ccea32",
}


def test_the_policy_text_is_pinned_to_its_version() -> None:
    assert POLICY_DIGESTS.get(PROMPT_VERSION) == POLICY_SHA256
