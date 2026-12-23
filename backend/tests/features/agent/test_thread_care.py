"""What follows a turn: the title, the summary, and the run's numbers and spans (step 5b)."""

import uuid

from prometheus_client import CollectorRegistry

from gorbusha.core.ai.requests import ReasoningEffort
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.after_turn import AfterTurn, ThreadTask
from gorbusha.features.agent.application.thread_care import TITLE_TOKENS, ThreadCare
from gorbusha.features.agent.application.title_backfill import TitleBackfill
from gorbusha.features.agent.application.title_models import TitleModels
from gorbusha.features.agent.contracts.events import TurnCompleted
from gorbusha.features.billing.contracts import TOKEN_ALLOWANCE
from gorbusha.features.identity.contracts import CONSENT_READER
from tests.features.agent.test_context import text_of
from tests.features.agent.turn_bench import ROUTE, TurnBench, stream_of
from tests.features.agent.turn_doubles import SentTasks, Terms, Utility
from tests.harness.connections import fetch_rows

LONG = "word " * 700


async def thread_row(bench: TurnBench, thread: str) -> dict[str, object]:
    """The thread's title, its source, its summary and the last message folded."""
    rows = await fetch_rows(
        bench.connection,
        "SELECT title, title_source, summary, summary_upto FROM agent_threads WHERE id = %s",
        (uuid.UUID(thread),),
    )
    return dict(rows[0])


def care(bench: TurnBench, utility: Utility) -> ThreadCare:
    """The thread's care with the utility model double and the bench's consents."""
    ports = PortDirectory()
    terms = Terms()
    ports.install([CONSENT_READER.bind(terms), TOKEN_ALLOWANCE.bind(terms)])
    titles = TitleModels((ports, bench.db.transactions), standard=ROUTE, utility=ROUTE)
    return ThreadCare(bench.db.transactions, (utility, ROUTE), ports, titles)


async def follow(bench: TurnBench, person: uuid.UUID, thread: str) -> list[str]:
    """The tasks a completed turn of the thread sends."""
    sent = SentTasks()
    async with bench.db.transactions.begin(TenancyScope(person)) as session:
        event = TurnCompleted(thread_id=uuid.UUID(thread), run_id=uuid.uuid4(), user_id=person)
        await AfterTurn(sent).follow(session, event)
    return [name for name, _ in sent.sent]


async def test_a_first_answer_names_the_thread_unless_the_person_did(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    named, renamed = await turn_bench.thread(person), await turn_bench.thread(person)
    for thread in (named, renamed):
        await turn_bench.ask(person, thread, "What is a vector database?")
    after_first = await follow(turn_bench, person, named)
    await turn_bench.http.patch(
        f"/v1/agent/threads/{renamed}",
        json={"title": "Mine"},
        headers={"Authorization": f"Bearer person:{person}"},
    )
    utility = Utility(['"Vector databases."', "Ignored"])

    for thread in (named, renamed):
        await care(turn_bench, utility).title(
            ThreadTask(user_id=person, thread_id=uuid.UUID(thread))
        )
    await turn_bench.ask(person, named, "And a graph database?")

    assert after_first == ["agent.title_thread"]
    assert await follow(turn_bench, person, named) == []
    assert (await thread_row(turn_bench, named))["title"] == "Vector databases"
    assert (await thread_row(turn_bench, named))["title_source"] == "model"
    assert (await thread_row(turn_bench, renamed))["title"] == "Mine"
    assert len(utility.requests) == 1
    assert utility.requests[0].reasoning is ReasoningEffort.NONE
    assert utility.requests[0].max_output_tokens == TITLE_TOKENS


async def test_a_fragment_is_not_taken_as_a_title_and_is_retried_next_turn(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    await turn_bench.ask(person, thread, "What is a vector database?")
    task = ThreadTask(user_id=person, thread_id=uuid.UUID(thread))
    utility = Utility(['"for"', "Vector databases"])

    await care(turn_bench, utility).title(task)
    kept_question = await thread_row(turn_bench, thread)
    retried = await follow(turn_bench, person, thread)
    await care(turn_bench, utility).title(task)
    renamed = await thread_row(turn_bench, thread)

    assert kept_question["title_source"] == "question"
    assert retried == ["agent.title_thread"]
    assert renamed["title"] == "Vector databases"
    assert renamed["title_source"] == "model"


async def test_backfill_requeues_recent_question_titled_threads(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    answered = await turn_bench.thread(person)
    await turn_bench.ask(person, answered, "What is a vector database?")
    renamed = await turn_bench.thread(person)
    await turn_bench.http.patch(
        f"/v1/agent/threads/{renamed}",
        json={"title": "Mine"},
        headers={"Authorization": f"Bearer person:{person}"},
    )
    sent = SentTasks()

    async with turn_bench.sweeping() as transactions:
        count = await TitleBackfill(transactions, sent).sweep()

    assert count == 1
    assert [(name, payload.thread_id) for name, payload in sent.sent] == [
        ("agent.title_thread", uuid.UUID(answered))
    ]


async def test_a_long_thread_folds_into_a_summary_that_keeps_its_first_question(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    await turn_bench.ask(person, thread, "Oldest question")
    for _ in range(4):
        await turn_bench.ask(person, thread, LONG)
    task = ThreadTask(user_id=person, thread_id=uuid.UUID(thread))
    utility = Utility(["They discussed words.", "Unused"])

    sent = await follow(turn_bench, person, thread)
    await care(turn_bench, utility).compact(task)
    folded = await thread_row(turn_bench, thread)
    await care(turn_bench, utility).compact(task)
    await turn_bench.ask(person, thread, "Newest question")
    request = turn_bench.model.calls[-1]

    assert "agent.compact_thread" in sent
    assert str(folded["summary"]).startswith(
        "The conversation began with this question:\nOldest question\n\nThey discussed words."
    )
    assert folded["summary_upto"] is not None
    assert await thread_row(turn_bench, thread) == folded
    assert len(utility.requests) == 1
    assert "<<untrusted source=memory id=" in text_of(utility.requests[0], 1)
    assert "They discussed words." in text_of(request, 0)
    assert "Oldest question" not in [
        text_of(request, i) for i in range(1, len(request.messages) - 1)
    ]


def sample(registry: CollectorRegistry, name: str, **labels: str) -> float:
    """A metric's sample, 0 when absent."""
    return registry.get_sample_value(name, labels) or 0.0


async def test_a_turn_records_its_model_cost_times_numbers_and_spans(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    registry, spans = turn_bench.observed

    events = stream_of(await turn_bench.ask(person, thread))
    # Спан прогона закрывается после терминального события: ход дожидается своего конца.
    await turn_bench.queue.settle()
    run_id = events[0][2]["run_id"]
    row = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT model, cost_micro_usd, ttft_ms, overhead_ms, duration_ms FROM agent_runs"
            " WHERE id = %s",
            (uuid.UUID(run_id),),
        )
    )[0]
    names = {span.name: span for span in spans.get_finished_spans()}

    assert (row["model"], row["cost_micro_usd"]) == ("probe/leo", 1_200)
    assert row["ttft_ms"] is not None
    assert 0 <= row["overhead_ms"] <= row["duration_ms"]
    assert sample(registry, "gorbusha_agent_turns_total", channel="web", outcome="answered") == 1
    assert (
        sample(
            registry,
            "gorbusha_agent_platform_overhead_seconds_count",
        )
        == 1
    )
    assert sample(registry, "gorbusha_agent_queue_pickup_seconds_count") == 1
    assert sample(registry, "gorbusha_agent_context_tokens_count", segment="question") == 1
    assert sample(registry, "gorbusha_agent_turn_rounds_sum") == 1
    assert {"agent.run", "agent.context"} <= set(names)
    assert names["agent.run"].attributes == {"agent.run_id": run_id, "agent.turn_kind": "new"}
