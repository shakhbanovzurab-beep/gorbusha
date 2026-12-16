"""Leo makes a reversible change itself, through the gateway, in a clean run (ADR 0098 LO-D1).

A reversible write of a run that read nothing from outside takes effect at once, while the
person keeps the switch on: it is stored approved `auto`, audited, carried out once under its
key, announced settled with the data it changed, and the model goes on with the slice's
answer — the run does not pause. With the switch off, after text from outside, or for a
change that cannot be undone exactly, the change waits for a card as before.
"""

import uuid
from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.features.agent.domain.actions import ProposalOrigin
from gorbusha.features.agent.domain.autonomy import runs_at_once
from gorbusha.features.agent.domain.friction import Friction, friction_rule
from gorbusha.features.agent.infrastructure.autonomy_prompts import DONE, UNKNOWN
from tests.features.agent.action_bench import WRITE, ActionBench
from tests.features.agent.tool_doubles import ProbeTools, calling, saying
from tests.features.agent.turn_bench import stream_of

MOVE = ("tasks__move", '{"query": "Call Anna"}')
MOVE2 = ("tasks__move", '{"query": "Call Boris"}')
WRITE2 = ("tasks__create", '{"query": "Call Boris"}')
SEARCH = ("notes__search", '{"query": "budget"}')
ACTION = "SELECT status, approved_via, items FROM agent_actions WHERE id = %s"
AUDIT = "SELECT event, via FROM agent_audit WHERE action_id = %s ORDER BY created_at, event"
RUN = "SELECT status, outcome_code FROM agent_runs WHERE id = %s"


@pytest.fixture
def probe_tools() -> ProbeTools:
    """The probe with its reversible write."""
    return ProbeTools(reversible=True)


def kinds(events: Sequence[tuple[str, int, Mapping[str, Any]]]) -> list[str]:
    return [kind for kind, _, _ in events]


def row_id(card: dict[str, object]) -> uuid.UUID:
    return uuid.UUID(str(card["id"]))


def tool_texts(bench: ActionBench, call: int) -> list[str]:
    """What the model read back from its tools in one of its calls."""
    return [
        "".join(getattr(part, "text", "") for part in message.parts)
        for message in bench.turns.model.calls[call].messages
        if message.role.value == "tool"
    ]


@pytest.mark.parametrize(
    ("reversibility", "friction", "origin", "autonomy", "at_once"),
    [
        (Reversibility.REVERSIBLE, Friction.STANDARD, ProposalOrigin.TURN, True, True),
        (Reversibility.REVERSIBLE, Friction.STANDARD, ProposalOrigin.TURN, False, False),
        (Reversibility.REVERSIBLE, Friction.WARNING, ProposalOrigin.TURN, True, False),
        (Reversibility.COMPENSABLE, Friction.STANDARD, ProposalOrigin.TURN, True, False),
        (Reversibility.IRREVERSIBLE, Friction.STANDARD, ProposalOrigin.TURN, True, False),
        (Reversibility.REVERSIBLE, Friction.STANDARD, ProposalOrigin.PROPOSAL_PORT, True, False),
    ],
)
def test_only_a_reversible_change_that_asks_for_no_care_runs_at_once(
    reversibility: Reversibility,
    friction: Friction,
    origin: ProposalOrigin,
    autonomy: bool,  # noqa: FBT001 — параметр таблицы
    at_once: bool,  # noqa: FBT001 — параметр таблицы
) -> None:
    assert runs_at_once(reversibility, friction, origin, autonomy=autonomy) is at_once


def test_text_from_outside_always_asks_for_a_card() -> None:
    friction = friction_rule(Taint.EXTERNAL, Reversibility.REVERSIBLE)

    assert not runs_at_once(Reversibility.REVERSIBLE, friction, ProposalOrigin.TURN, autonomy=True)


async def test_a_reversible_change_of_a_clean_run_is_made_at_once_and_the_run_goes_on(
    action_bench: ActionBench,
) -> None:
    person = uuid.uuid4()
    thread = await action_bench.turns.thread(person)
    action_bench.turns.model.calls.clear()
    action_bench.turns.model.scripts = [calling(MOVE), saying("Moved.")]

    events = stream_of(await action_bench.turns.ask(person, thread, "Move the task."))
    updated = next(data for kind, _, data in events if kind == "action.updated")
    card = updated["action"]
    row = (await action_bench.rows(ACTION, uuid.UUID(card["id"])))[0]
    run = (await action_bench.rows(RUN, uuid.UUID(events[0][2]["run_id"])))[0]

    assert kinds(events)[:4] == ["run.started", "step.started", "step.completed", "action.updated"]
    assert "action.proposed" not in kinds(events)
    assert "run.paused" not in kinds(events)
    assert kinds(events)[-1] == "run.completed"
    assert (card["status"], card["auto"], card["tool"]) == ("succeeded", True, "tasks.move")
    assert updated["invalidates"] == ["tasks"]
    assert (row["status"], row["approved_via"]) == ("succeeded", "auto")
    assert row["items"][0]["state"] == "succeeded"
    assert action_bench.turns.tools.executed == [f"{card['id']}:0"]
    assert (run["status"], run["outcome_code"]) == ("completed", "answered")
    assert [(r["event"], r["via"]) for r in await action_bench.rows(AUDIT, row_id(card))] == [
        ("approved", "auto"), ("proposed", None),
    ]  # fmt: skip
    (read_back,) = tool_texts(action_bench, 1)
    assert read_back.startswith(DONE.split("{result}")[0])
    assert "Call Anna" in read_back


async def test_with_the_switch_off_a_reversible_change_waits_for_a_card(
    action_bench: ActionBench,
) -> None:
    person = uuid.uuid4()
    await action_bench.move(
        "INSERT INTO agent_settings (user_id, autonomy) VALUES (%s, false)", person
    )
    thread = await action_bench.turns.thread(person)
    action_bench.turns.model.calls.clear()
    action_bench.turns.model.scripts = [calling(MOVE), saying("Waiting.")]

    events = stream_of(await action_bench.turns.ask(person, thread, "Move the task."))
    card = next(data["action"] for kind, _, data in events if kind == "action.proposed")

    assert (card["status"], card["auto"]) == ("proposed", False)
    assert kinds(events)[-1] == "run.paused"
    assert action_bench.turns.tools.executed == []


async def test_after_text_from_outside_a_reversible_change_waits_for_a_careful_card(
    action_bench: ActionBench,
) -> None:
    person = uuid.uuid4()
    thread = await action_bench.turns.thread(person)
    action_bench.turns.model.calls.clear()
    action_bench.turns.model.scripts = [calling(SEARCH), calling(MOVE), saying("Waiting.")]

    events = stream_of(await action_bench.turns.ask(person, thread, "Move what they said."))
    card = next(data["action"] for kind, _, data in events if kind == "action.proposed")

    assert (card["status"], card["auto"], card["warning"]) == ("proposed", False, True)
    assert card["taint"] == "meeting:speech"
    assert kinds(events)[-1] == "run.paused"
    assert action_bench.turns.tools.executed == []


async def test_a_change_the_slice_refuses_is_read_back_as_not_done(
    action_bench: ActionBench,
) -> None:
    person = uuid.uuid4()
    action_bench.turns.tools.refuse_execute = True
    thread = await action_bench.turns.thread(person)
    action_bench.turns.model.calls.clear()
    action_bench.turns.model.scripts = [calling(MOVE), saying("It did not work.")]

    events = stream_of(await action_bench.turns.ask(person, thread, "Move the task."))
    card = next(data["action"] for kind, _, data in events if kind == "action.updated")
    failed = next(data for kind, _, data in events if kind == "step.failed")

    assert (card["status"], card["auto"], card["outcome"]) == ("failed", True, "failed")
    assert failed["code"] == "failed"
    assert kinds(events)[-1] == "run.completed"
    (read_back,) = tool_texts(action_bench, 1)
    assert read_back.startswith("The change was not made")
    assert read_back != UNKNOWN


async def test_changes_of_one_round_are_made_in_order_beside_one_card(
    action_bench: ActionBench,
) -> None:
    person = uuid.uuid4()
    thread = await action_bench.turns.thread(person)
    action_bench.turns.model.calls.clear()
    action_bench.turns.model.scripts = [calling(MOVE, WRITE, MOVE2, WRITE2), saying("Partly.")]

    events = stream_of(await action_bench.turns.ask(person, thread, "Do all four."))
    made = [data["action"] for kind, _, data in events if kind == "action.updated"]
    cards = [data["action"] for kind, _, data in events if kind == "action.proposed"]

    assert [card["status"] for card in made] == ["succeeded", "succeeded"]
    assert [card["tool"] for card in cards] == ["tasks.create"]
    assert kinds(events)[-1] == "run.paused"
    assert action_bench.turns.tools.executed == [f"{card['id']}:0" for card in made]


async def test_a_repeated_write_is_refused_instead_of_executing_twice(
    action_bench: ActionBench,
) -> None:
    person = uuid.uuid4()
    thread = await action_bench.turns.thread(person)
    action_bench.turns.model.calls.clear()
    action_bench.turns.model.scripts = [calling(MOVE), calling(MOVE), saying("Done.")]

    events = stream_of(await action_bench.turns.ask(person, thread, "Move it twice."))
    made = [data["action"] for kind, _, data in events if kind == "action.updated"]

    assert len(made) == 1
    assert len(action_bench.turns.tools.executed) == 1
    assert any("duplicate_call" in text for text in tool_texts(action_bench, 2))
