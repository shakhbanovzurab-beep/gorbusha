"""Leo's voice conversations over the agent (LEO-voice step 4, ADR 0070 LV-D4…LV-D6).

A conversation opens on the person's thread after a text turn's checks; the voice model's tool
calls run through the agent's round — a read answers it with its sources noted, a write
becomes a card and never runs — and every exchange lands in the thread as a run of channel
`voice` with the person's phrase and Leo's answer.
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.keys import PortBinding
from gorbusha.features.agent.contracts.voice import VoiceExchange, VoiceStart
from gorbusha.features.agent.infrastructure.person_records import AgentSettingsRecord
from gorbusha.features.agent.infrastructure.voice_prompts import ASK_ALOUD
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountReader
from tests.features.agent.action_bench import ActionBench
from tests.features.agent.thread_bench import ThreadBench
from tests.features.agent.turn_bench import TurnBench
from tests.features.agent.voice_doubles import Accounts, Heard, agent_voices, phrase
from tests.harness.connections import fetch_rows

PLAIN = VoiceStart(workspace_id=None, thread_id=None, path=None, locale="en")
RUNS = "SELECT channel, status, tool_calls, routing FROM agent_runs WHERE thread_id = %s"


@pytest.fixture
def extra_bindings() -> tuple[PortBinding[Any], ...]:
    """A store account for workspace voice conversations."""
    return (ACCOUNT_READER.bind(cast("AccountReader", Accounts())),)


MESSAGES = (
    "SELECT role, status, text, action_ids FROM agent_messages WHERE thread_id = %s "
    "ORDER BY created_at"
)


def exchange(question: str, answer: str, *, interrupted: bool = False) -> VoiceExchange:
    """An exchange that took two seconds."""
    ended = datetime.now(UTC)
    return VoiceExchange(question, answer, ended - timedelta(seconds=2), ended, interrupted)


async def test_a_read_answers_the_voice_model_and_the_exchange_lands_in_a_new_thread(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person = uuid.uuid4()
    talk = await agent_voices(action_bench).open(Principal(person, 0), PLAIN)
    heard = Heard()

    read = ("c-1", "notes__search", '{"query": "budget"}')
    answer = await talk.call(read, heard, heard=phrase("What about the budget?"))
    await talk.record(exchange("What about the budget?", "Travel was cut by a fifth."))

    names = {tool.name for tool in talk.tools}
    offered = {schema.name for schema in talk.offer.schemas()}
    # Догрузить набор голос не может: все доступные наборы приходят сразу, целиком.
    assert talk.offer.deferred == []
    assert names == offered - {"core__load_toolset"}
    assert {"notes__search", "tasks__create", "archive__search"} <= names
    # Без судьи голосового одобрения инструмента подтверждения нет.
    assert "core__navigate" in names
    assert not names & {"core__load_toolset", "core__confirm"}
    assert "Budget review" in json.loads(answer)["result"]
    assert "Speak in the language the person speaks" in talk.instruction
    assert talk.cross_border_consent is False
    assert turn_bench.tools.ran == ["budget"]
    assert heard.steps == [("notes.search", "running"), ("notes.search", "done")]
    rows = await fetch_rows(turn_bench.connection, RUNS, (talk.thread_id,))
    assert [(r["channel"], r["status"], r["tool_calls"]) for r in rows] == [
        ("voice", "completed", 1)
    ]
    assert "notes" in rows[0]["routing"]["used"]
    assert "notes" in rows[0]["routing"]["selected"]
    messages = await fetch_rows(turn_bench.connection, MESSAGES, (talk.thread_id,))
    assert [(m["role"], m["text"]) for m in messages] == [
        ("user", "What about the budget?"),
        ("assistant", "Travel was cut by a fifth."),
    ]


async def test_a_write_becomes_a_card_that_never_runs_and_an_interruption_is_stopped(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person = uuid.uuid4()
    thread = uuid.UUID(await turn_bench.thread(person))
    start = VoiceStart(workspace_id=None, thread_id=thread, path=None, locale="en")
    talk = await agent_voices(action_bench).open(Principal(person, 0), start)
    heard = Heard()

    write = ("c-1", "tasks__create", '{"query": "Call Anna"}')
    told = json.loads(await talk.call(write, heard, heard=phrase("Remind me to call Anna.")))
    await talk.record(exchange("Remind me to call Anna.", "It is ready to", interrupted=True))
    await talk.record(exchange("", ""))

    assert talk.thread_id == thread
    assert len(heard.cards) == 1
    # Без судьи карточку одобряют только на экране, и Leo говорит об этом.
    assert told["card"]["action_id"] == str(heard.cards[0])
    assert "only be approved there" in told["card"]["next"]
    assert turn_bench.tools.executed == []
    messages = await fetch_rows(turn_bench.connection, MESSAGES, (thread,))
    assert [(m["role"], m["status"]) for m in messages] == [
        ("user", None),
        ("assistant", "stopped"),
    ]
    assert messages[-1]["action_ids"] == heard.cards
    assert len(await fetch_rows(turn_bench.connection, RUNS, (thread,))) == 1


async def test_voice_is_refused_when_switched_off_or_in_another_space(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person, stranger = uuid.uuid4(), uuid.uuid4()
    thread = uuid.UUID(await turn_bench.thread(person))
    turns = agent_voices(action_bench)
    elsewhere = VoiceStart(workspace_id=uuid.uuid4(), thread_id=thread, path=None, locale="en")
    theirs = VoiceStart(workspace_id=None, thread_id=thread, path=None, locale="en")

    with pytest.raises(AppError) as other_space:
        await turns.open(Principal(person, 0), elsewhere)
    with pytest.raises(AppError) as not_theirs:
        await turns.open(Principal(stranger, 0), theirs)
    async with turn_bench.db.transactions.begin(TenancyScope(person)) as session:
        session.add(AgentSettingsRecord(user_id=person, voice_mode=False))
    with pytest.raises(AppError) as switched_off:
        await turns.open(Principal(person, 0), theirs)

    assert [e.value.code for e in (other_space, not_theirs, switched_off)] == [
        "thread_not_found", "thread_not_found", "voice_mode_off",
    ]  # fmt: skip


async def test_voice_opens_a_cabinet_page_like_a_text_turn(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person = uuid.uuid4()
    talk = await agent_voices(action_bench).open(Principal(person, 0), PLAIN)
    heard = Heard()

    await talk.call(
        ("c-1", "core__navigate", '{"to": "/app/kanban"}'), heard, heard=phrase("Open my board")
    )

    assert heard.navigations == ["/app/kanban"]


async def test_voice_on_a_cabinet_page_still_gets_every_allowed_toolset(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person = uuid.uuid4()
    start = VoiceStart(workspace_id=None, thread_id=None, path="/store/sales", locale="en")

    talk = await agent_voices(action_bench).open(Principal(person, 0), start)
    offered = {schema.name for schema in talk.tools}

    # Страница не сужает голосовую сессию: загрузить пропущенный набор позже она не может.
    assert talk.offer.deferred == []
    assert {"notes__search", "tasks__create", "archive__search"} <= offered


async def test_ask_user_in_voice_asks_aloud_without_a_paused_clarification(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person = uuid.uuid4()
    talk = await agent_voices(action_bench).open(Principal(person, 0), PLAIN)
    heard = Heard()
    arguments = '{"question": "Which status?", "options": ["Paid", "Pending"]}'

    told = json.loads(
        await talk.call(("c-1", "core__ask_user", arguments), heard, heard=phrase("Change."))
    )
    await talk.record(exchange("Change.", "Which status: paid or pending?"))

    clarifications = await fetch_rows(
        turn_bench.connection, "SELECT count(*) AS n FROM agent_clarifications"
    )
    runs = await fetch_rows(turn_bench.connection, RUNS, (talk.thread_id,))
    assert told == {
        "status": "asking", "question": "Which status?", "options": ["Paid", "Pending"],
        "allow_free_text": True, "allow_multiple": False, "instruction": ASK_ALOUD,
    }  # fmt: skip
    assert heard.steps == [("core.ask_user", "running"), ("core.ask_user", "done")]
    assert clarifications[0]["n"] == 0
    assert [(r["status"], r["tool_calls"]) for r in runs] == [("completed", 1)]


async def test_a_voice_conversation_carries_the_workspace_scope(
    turn_bench: TurnBench, action_bench: ActionBench, thread_bench: ThreadBench
) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    await thread_bench.workspace(org, person)
    thread = await thread_bench.thread(person, org)
    start = VoiceStart(
        workspace_id=org, thread_id=uuid.UUID(thread), path="/app/products", locale="en"
    )

    talk = await agent_voices(action_bench).open(Principal(person, 0), start)

    # Инструменты хода получают scope из этих условий: без org_id они отвечают forbidden.
    assert (talk.terms.org_id, talk.terms.path) == (org, "/app/products")
    assert "They work for Sklad, a store" in talk.instruction
    assert "Gorbusha system map." in talk.instruction
    assert "The person is on the page /app/products of Gorbusha." in talk.instruction
    assert "Now:" in talk.instruction


async def test_a_voice_conversation_goes_on_from_the_thread_s_chat(
    turn_bench: TurnBench, action_bench: ActionBench
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    await turn_bench.ask(person, thread, "Which suppliers have the iPhone 18 in stock?")
    await turn_bench.connection.execute(
        "UPDATE agent_threads SET summary = 'The person compares iPhone prices.' WHERE id = %s",
        (uuid.UUID(thread),),
    )
    start = VoiceStart(workspace_id=None, thread_id=uuid.UUID(thread), path=None, locale="en")

    talk = await agent_voices(action_bench).open(Principal(person, 0), start)

    told = talk.instruction
    assert "You are talking with Anna Petrova." in told
    assert "Their time zone is Europe/Berlin." in told
    assert "The person compares iPhone prices." in told
    assert "The conversation so far in this thread" in told
    assert "The person: Which suppliers have the iPhone 18 in stock?" in told
    assert "Leo: Hello, world." in told
    assert told.count("<<untrusted source=conversation") == 2
    # Свой разговор человека заражения не даёт: голосовое одобрение остаётся возможным.
    assert talk.taint[0] == 0
