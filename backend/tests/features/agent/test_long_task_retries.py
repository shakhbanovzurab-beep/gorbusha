"""A long turn retries refused calls and re-reads data changed by a write."""

import uuid

import pytest

from gorbusha.features.agent.application.plain_messages import text_of
from tests.features.agent.action_bench import ActionBench
from tests.features.agent.tool_doubles import ProbeTools, calling, saying
from tests.features.agent.turn_bench import stream_of

SEARCH_ONE = ("notes__search", '{"query": "one"}')
TASKS_SEARCH = ("tasks__search", '{"query": "budget"}')
WRITE_ANNA = ("tasks__create", '{"query": "Call Anna"}')
WRITE_BORIS = ("tasks__create", '{"query": "Call Boris"}')
MOVE_ANNA = ("tasks__move", '{"query": "Anna"}')
MOVE_BORIS = ("tasks__move", '{"query": "Boris"}')
MOVE_IRIS = ("tasks__move", '{"query": "Iris"}')


@pytest.fixture
def probe_tools() -> ProbeTools:
    """The probe with its reversible write."""
    return ProbeTools(reversible=True)


async def test_a_write_that_keeps_failing_can_be_tried_again_and_is_explained(
    action_bench: ActionBench,
) -> None:
    turns, person = action_bench.turns, uuid.uuid4()
    thread = await turns.thread(person)
    turns.tools.refuse_execute = True
    turns.model.calls.clear()
    turns.model.scripts = [
        calling(MOVE_ANNA),
        calling(MOVE_BORIS),
        calling(MOVE_IRIS),
        saying("Could not move them."),
    ]

    events = stream_of(await turns.ask(person, thread, "Move three tasks."))
    actions = await action_bench.rows(
        "SELECT status FROM agent_actions WHERE user_id = %s ORDER BY created_at", person
    )

    assert [action["status"] for action in actions] == ["failed", "failed", "failed"]
    assert "failed" in "\n".join(text_of(message) for message in turns.model.calls[3].messages)
    assert events[-1][0] == "run.completed"


async def test_a_refused_card_call_can_be_proposed_after_the_first_card_is_decided(
    action_bench: ActionBench,
) -> None:
    turns, person = action_bench.turns, uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.calls.clear()
    turns.model.scripts = [
        calling(WRITE_ANNA, WRITE_BORIS),
        calling(WRITE_BORIS),
        saying("Both done."),
    ]

    events = stream_of(await turns.ask(person, thread, "Create two tasks."))
    first = next(data["action"] for kind, _, data in events if kind == "action.proposed")
    approved = await action_bench.decide(person, first, "approve")
    await action_bench.queue.settle()
    actions = await action_bench.rows(
        "SELECT status, items FROM agent_actions WHERE user_id = %s ORDER BY created_at", person
    )

    assert approved.json()["status"] == "succeeded"
    assert [action["status"] for action in actions] == ["succeeded", "proposed"]
    assert actions[1]["items"][0]["plan"] == {"query": "Call Boris"}


async def test_a_read_can_run_again_after_a_card_decision(action_bench: ActionBench) -> None:
    turns, person = action_bench.turns, uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.calls.clear()
    turns.model.scripts = [calling(SEARCH_ONE, WRITE_ANNA), calling(SEARCH_ONE), saying("Done.")]

    events = stream_of(await turns.ask(person, thread, "Read, change and check."))
    card = next(data["action"] for kind, _, data in events if kind == "action.proposed")
    assert turns.tools.ran == ["one"]

    approved = await action_bench.decide(person, card, "approve")
    await action_bench.queue.settle()

    assert approved.json()["status"] == "succeeded"
    assert turns.tools.ran == ["one", "one"]


async def test_a_write_releases_reads_of_the_invalidated_toolset(
    action_bench: ActionBench,
) -> None:
    turns, person = action_bench.turns, uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.calls.clear()
    turns.model.scripts = [
        calling(TASKS_SEARCH),
        calling(MOVE_BORIS),
        calling(TASKS_SEARCH),
        saying("Done."),
    ]

    events = stream_of(await turns.ask(person, thread, "Search, move and check."))

    assert events[-1][0] == "run.completed"
    assert turns.tools.ran == ["budget", "budget"]
    assert len(turns.tools.executed) == 1
