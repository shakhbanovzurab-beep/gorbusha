"""A model that keeps silent hands a waiting person's call to the next one (Leo engine, stage 1).

OpenRouter keeps a silent stream open with comments, so the socket's own timeout never fires:
what counts is the first piece of the answer.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest
from redis.asyncio import Redis

from gorbusha.core.ai import port
from gorbusha.core.ai.calls import CallOrigin, ModelRoute
from gorbusha.core.ai.requests import ReasoningEffort
from tests.core.ai.bench import AiBench, context
from tests.core.ai.test_routes import PRIMARY, QUESTION, ROUTE, models_asked, routed
from tests.doubles.openrouter import stream_answer, usage
from tests.harness.database_access import DatabaseAccess

SOON = timedelta(milliseconds=60)
AT_ONCE = replace(QUESTION, reasoning=ReasoningEffort.NONE)


class Silent(httpx.AsyncByteStream):
    """Comments that keep the connection alive, then a late answer."""

    def __init__(self, quiet: timedelta) -> None:
        self._quiet = quiet

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for _ in range(10):
            yield b": OPENROUTER PROCESSING\n\n"
            await asyncio.sleep(self._quiet.total_seconds() / 10)
        yield stream_answer(["Late."], usage(9, 1, cost=0.0001)).content


async def words(bench: AiBench, route: ModelRoute, *, origin: CallOrigin, reasoning: bool) -> str:
    request = replace(AT_ONCE, reasoning=ReasoningEffort.HIGH) if reasoning else AT_ONCE
    called = replace(context("turn:1"), origin=origin)
    return "".join(
        [piece.text async for piece in bench.providers.stream_chat(called, route, request)]
    )


@pytest.fixture(autouse=True)
def _short_patience(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(port, "FIRST_PIECE", SOON)


async def test_silence_moves_the_call_to_the_next_model_without_a_retry(
    db: DatabaseAccess, valkey: Redis
) -> None:
    bench = await routed(db, valkey)
    bench.openrouter.answer(
        "chat/completions", httpx.Response(200, stream=Silent(timedelta(seconds=30)))
    )
    bench.openrouter.answer("chat/completions", stream_answer(["Hello."], usage(9, 1, cost=0.0001)))

    said = await words(bench, ROUTE, origin=CallOrigin.INTERACTIVE, reasoning=False)

    assert said == "Hello."
    assert models_asked(bench) == ["probe/primary", "probe/fallback"]


@pytest.mark.parametrize(
    ("route", "origin", "reasoning"),
    [
        pytest.param(ModelRoute(PRIMARY), CallOrigin.INTERACTIVE, False, id="no-other-model"),
        pytest.param(ROUTE, CallOrigin.BACKGROUND, False, id="nobody-waits"),
        pytest.param(ROUTE, CallOrigin.INTERACTIVE, True, id="the-model-thinks"),
    ],
)
async def test_a_slow_model_is_waited_for_when_leaving_it_would_not_help(
    db: DatabaseAccess, valkey: Redis, route: ModelRoute, origin: CallOrigin, *, reasoning: bool
) -> None:
    bench = await routed(db, valkey)
    bench.openrouter.answer("chat/completions", httpx.Response(200, stream=Silent(3 * SOON)))

    assert await words(bench, route, origin=origin, reasoning=reasoning) == "Late."
    assert models_asked(bench) == ["probe/primary"]
