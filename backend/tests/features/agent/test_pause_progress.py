"""What a paused run keeps of its progress, and how it counts its rounds after the pause."""

import uuid

from gorbusha.features.agent.application.run_progress_snapshot import (
    progress_snapshot,
    restore_progress,
)
from gorbusha.features.agent.application.run_progress_state import ProgressState
from tests.features.agent.action_bench import WRITE, ActionBench
from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import stream_of
from tests.harness.connections import fetch_rows

SEARCH = ("notes__search", '{"query": "goods"}')


async def test_a_card_pauses_and_restores_the_full_determinism(action_bench: ActionBench) -> None:
    turns = action_bench.turns
    person = uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.scripts = [calling(SEARCH), calling(WRITE), saying("Done.")]

    events = stream_of(await turns.ask(person, thread, "Sort goods."))
    card = next(data["action"] for kind, _, data in events if kind == "action.proposed")
    approved = await action_bench.decide(person, card, "approve")
    await action_bench.queue.settle()
    run_id = uuid.UUID(events[0][2]["run_id"])
    [run] = await fetch_rows(
        turns.connection, "SELECT rounds, determinism FROM agent_runs WHERE id = %s", (run_id,)
    )

    assert approved.json()["status"] == "succeeded"
    assert run["rounds"] == 3
    assert run["determinism"]["rounds"] == 3
    assert len(run["determinism"]["served"]) == 3


def test_a_verified_completion_outlives_a_pause_and_an_older_plan_is_ignored() -> None:
    done = ProgressState(completed_by="inventory.build_taxonomy")

    assert progress_snapshot(ProgressState()) is None
    assert restore_progress(progress_snapshot(done) or {}).completed_by == done.completed_by
    # Ходы, вставшие на паузу до ADR 0120, хранили план: он больше ничего не значит.
    assert restore_progress({"plan": {"goal": "Sort goods", "stages": []}}) == ProgressState()
