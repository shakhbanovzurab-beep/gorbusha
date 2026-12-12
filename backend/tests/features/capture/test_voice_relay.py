"""The voice relay between the cabinet and Gemini (LEO-voice step 5, ADR 0070 LV-D2, LV-D7)."""

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from itertools import count

import pytest

from gorbusha.core.ai.errors import AiFailure
from gorbusha.core.ai.results import (
    LiveAudio,
    LiveChannel,
    LiveEnd,
    LiveInterrupted,
    LiveText,
    LiveToolCall,
    LiveToolsCancelled,
    LiveTurnEnd,
)
from gorbusha.features.capture.channels.voice_links import RelayTimes
from gorbusha.features.capture.channels.voice_relay import VoiceRelay
from gorbusha.features.capture.domain.voice import VoiceEnd
from gorbusha.features.capture.infrastructure.voice_texts import TOOL_FAILED
from tests.features.capture.relay_doubles import CARD, FOUND, Cabinet, Gemini, Minutes, Talk, until

SPEECH = b"\x01\x00" * 8
TICK = timedelta(milliseconds=10)
SOON = timedelta(milliseconds=60)
QUICK = RelayTimes(check_every=TICK)
MOMENT = datetime(2026, 12, 1, 9, tzinfo=UTC)


def relay_of(
    talk: Talk | None = None, times: RelayTimes = QUICK, minutes: Minutes | None = None
) -> tuple[VoiceRelay, Cabinet, Gemini, Talk]:
    """A relay over doubles."""
    cabinet, gemini, talk = Cabinet(), Gemini(), talk or Talk()
    return VoiceRelay((cabinet, gemini), (talk, minutes or Minutes()), times), cabinet, gemini, talk


def heard(text: str, *, final: bool = True) -> LiveText:
    """The person's words."""
    return LiveText(text, LiveChannel.INPUT, final=final)


def said(text: str) -> LiveText:
    """Leo's words."""
    return LiveText(text, LiveChannel.OUTPUT, final=True)


async def test_a_question_a_read_and_a_spoken_answer_make_one_exchange() -> None:
    relay, cabinet, gemini, talk = relay_of()
    running = asyncio.create_task(relay.run())
    await cabinet.inbox.put(SPEECH)
    talk.gate.clear()
    await gemini.put(heard("What about the budget?"), LiveToolCall("c-1", "notes__search", "{}"))
    # Gemini заканчивает ход сразу после вызова, до ответа инструмента.
    await gemini.put(LiveTurnEnd())
    await until(lambda: talk.calls)
    talk.gate.set()
    await until(lambda: gemini.results)
    await gemini.put(said("Travel was cut."), LiveAudio(SPEECH, 24_000), LiveTurnEnd())
    await until(lambda: talk.exchanges)
    await cabinet.inbox.put(json.dumps({"type": "end"}))

    assert await running is VoiceEnd.ENDED
    assert (gemini.audio, cabinet.audio, gemini.results) == ([SPEECH], [SPEECH], [("c-1", FOUND)])
    assert talk.heard == ["What about the budget?"]
    assert cabinet.kinds() == [
        "state:listening", "transcript:person", "state:thinking", "step:running", "step:done",
        "transcript:leo", "state:speaking", "state:listening",
    ]  # fmt: skip
    [exchange] = talk.exchanges
    assert (exchange.question, exchange.answer, exchange.interrupted) == (
        "What about the budget?", "Travel was cut.", False,
    )  # fmt: skip


async def test_an_interruption_stops_the_answer_cancels_the_call_and_opens_the_next_phrase() -> (
    None
):
    talk = Talk()
    talk.gate.clear()
    relay, cabinet, gemini, _ = relay_of(talk)
    running = asyncio.create_task(relay.run())
    await gemini.put(heard("Book a room."), LiveToolCall("c-1", "tasks__create", "{}"))
    await until(lambda: talk.calls)
    await gemini.put(said("Let me"), heard("Stop,", final=False), LiveInterrupted())
    await gemini.put(LiveToolsCancelled(("c-1",)), LiveEnd(AiFailure.PROVIDER_ERROR))

    assert await running is VoiceEnd.PROVIDER
    assert gemini.results == []
    assert {"type": "interrupted"} in cabinet.sent
    assert [(e.question, e.answer, e.interrupted) for e in talk.exchanges] == [
        ("Book a room.", "Let me", True), ("Stop,", "", True),
    ]  # fmt: skip


async def test_a_call_carries_when_the_phrase_began_even_after_it_opens_the_next_exchange() -> None:
    ticks = count()
    talk = Talk()
    cabinet, gemini = Cabinet(), Gemini()
    clocks = (lambda: MOMENT + timedelta(seconds=next(ticks)), time.monotonic)
    relay = VoiceRelay((cabinet, gemini), (talk, Minutes()), QUICK, clocks)
    running = asyncio.create_task(relay.run())
    await gemini.put(heard("Book a room."), LiveToolCall("c-1", "tasks__create", "{}"))
    await until(lambda: gemini.results)
    # «Да» поверх слов Leo уходит в следующий обмен, но помнит, когда было сказано.
    await gemini.put(said("Book it?"), heard("Yes."), LiveTurnEnd())
    await until(lambda: talk.exchanges)
    await gemini.put(LiveToolCall("c-2", "core__confirm", "{}"))
    await until(lambda: len(gemini.results) == 2)
    await cabinet.inbox.put(None)

    assert await running is VoiceEnd.ENDED
    asked, answered = talk.phrases
    assert (asked.text, answered.text) == ("Book a room.", "Yes.")
    assert asked.began_at is not None
    assert answered.began_at is not None
    assert asked.began_at < answered.began_at < talk.exchanges[0].ended_at


async def test_a_card_and_its_voice_approval_reach_the_cabinet_and_a_failed_call_answers() -> None:
    talk = Talk()
    relay, cabinet, gemini, _ = relay_of(talk)
    running = asyncio.create_task(relay.run())
    await gemini.put(LiveToolCall("c-1", "tasks__create", "{}"))
    await until(lambda: gemini.results)
    await gemini.put(LiveToolCall("c-2", "core__confirm", "{}"))
    await until(lambda: len(gemini.results) == 2)
    talk.fail = True
    await gemini.put(LiveToolCall("c-3", "notes__search", "{}"))
    await until(lambda: len(gemini.results) == 3)
    await cabinet.inbox.put(None)

    assert await running is VoiceEnd.ENDED
    cards = [frame for frame in cabinet.sent if str(frame.get("type")).startswith("action.")]
    assert cards == [
        {"type": "action.proposed", "action_id": str(CARD)},
        {"type": "action.decided", "action_id": str(CARD)},
    ]
    assert gemini.results == [("c-1", FOUND), ("c-2", FOUND), ("c-3", TOOL_FAILED)]


@pytest.mark.parametrize(
    ("times", "left", "end"),
    [
        (RelayTimes(idle=SOON, check_every=TICK), 30, VoiceEnd.IDLE),
        (RelayTimes(longest=SOON, check_every=TICK), 30, VoiceEnd.TIME_LIMIT),
        (RelayTimes(minute=SOON, check_every=TICK), 2, VoiceEnd.MINUTES),
    ],
)
async def test_a_limit_ends_the_conversation(times: RelayTimes, left: int, end: VoiceEnd) -> None:
    relay, _, _, talk = relay_of(times=times, minutes=Minutes(left=left))

    assert await relay.run() is end
    assert talk.exchanges == []


async def test_the_drain_ends_it_and_what_was_said_is_kept_as_interrupted() -> None:
    relay, cabinet, gemini, talk = relay_of()
    running = asyncio.create_task(relay.run())
    await gemini.put(heard("Tell me"), said("Of"))
    await until(lambda: len(cabinet.sent) == 3)
    cabinet.stopping.set()

    assert await running is VoiceEnd.SHUTDOWN
    assert [(e.question, e.answer, e.interrupted) for e in talk.exchanges] == [
        ("Tell me", "Of", True)
    ]
