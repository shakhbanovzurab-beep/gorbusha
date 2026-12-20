"""The durable task plan and full determinism survive a pause on a card or a clarifying question."""

import json
import uuid

from gorbusha.core.ai.requests import ChatRequest
from gorbusha.features.agent.application.run_context import text_of
from tests.features.agent.action_bench import WRITE, ActionBench
from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows

PLAN = json.dumps(
    {
        "goal": "Sort all goods",
        "stages": [
            {"title": "Read goods", "status": "active", "detail": "catalog loaded"},
            {"title": "Assign goods", "status": "pending"},
        ],
    }
)
LOAD_COORDINATION = ("core__load_toolset", '{"name": "coordination"}')
PLAN_CALL = ("core__plan", PLAN)
ASK = (
    "core__ask_user",
    json.dumps(
        {
            "question": "Which categories?",
            "options": ["My products", "Catalogue"],
            "allow_free_text": True,
        }
    ),
)


def all_text(request: ChatRequest) -> str:
    return "\n".join(text_of(message) for message in request.messages)


async def test_a_card_pauses_and_restores_the_task_plan_and_full_determinism(
    action_bench: ActionBench,
) -> None:
    turns = action_bench.turns
    person = uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.calls.clear()
    turns.model.scripts = [
        calling(LOAD_COORDINATION),
        calling(PLAN_CALL),
        calling(WRITE),
        saying("Done."),
    ]

    events = stream_of(await turns.ask(person, thread, "Sort goods."))
    card = next(data["action"] for kind, _, data in events if kind == "action.proposed")
    paused = await fetch_rows(
        turns.connection,
        "SELECT digest FROM agent_messages WHERE thread_id = %s AND role = 'assistant'"
        " AND tool_calls IS NULL",
        (uuid.UUID(thread),),
    )
    assert paused[0]["digest"]["progress"]["plan"]["goal"] == "Sort all goods"

    approved = await action_bench.decide(person, card, "approve")
    await action_bench.queue.settle()
    epilogue = all_text(turns.model.calls[-1])
    run_id = uuid.UUID(events[0][2]["run_id"])
    run = (
        await fetch_rows(
            turns.connection,
            "SELECT rounds, determinism FROM agent_runs WHERE id = %s",
            (run_id,),
        )
    )[0]

    assert approved.json()["status"] == "succeeded"
    assert "Task plan from Gorbusha" in epilogue
    assert "1. [active] Read goods — catalog loaded" in epilogue
    assert "2. [pending] Assign goods" in epilogue
    assert run["rounds"] == 4
    assert run["determinism"]["rounds"] == 4
    assert len(run["determinism"]["served"]) == 4


async def test_a_clarifying_question_restores_the_task_plan_on_resume(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [
        calling(LOAD_COORDINATION),
        calling(PLAN_CALL),
        calling(ASK),
        saying("Done."),
    ]
    events = stream_of(await turn_bench.ask(person, thread, "Sort goods."))
    paused = next(data for kind, _, data in events if kind == "run.paused")
    clarification_id = uuid.UUID(paused["clarification_id"])
    answered = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "My products"},
        headers={"Authorization": f"Bearer person:{person}"},
    )
    await turn_bench.queue.settle()

    epilogue = all_text(turn_bench.model.calls[-1])
    assert answered.status_code == 200
    assert "Task plan from Gorbusha" in epilogue
    assert "1. [active] Read goods — catalog loaded" in epilogue
    assert "2. [pending] Assign goods" in epilogue
