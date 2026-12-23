"""The memory budget of large bodies: turns, refusals and what never waits."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

import httpx
import pytest
from fastapi import Body, FastAPI, Request
from starlette.types import Receive, Scope, Send

from gorbusha.core.web.body_budget import BodyBudget, BodyBudgetExhaustedError
from gorbusha.core.web.body_limit import BodyLimitMiddleware, read_body
from gorbusha.core.web.error_handlers import install_error_handlers
from gorbusha.core.web.request_ids import assign_request_id

MEGABYTE = 1024 * 1024
SHORT = timedelta(milliseconds=50)


async def test_bodies_take_turns_and_everyone_is_served() -> None:
    budget = BodyBudget(capacity=10, wait=timedelta(seconds=5))
    together = 0
    most = 0

    async def body() -> None:
        nonlocal together, most
        held = await budget.acquire(5)
        together += held
        most = max(most, together)
        await asyncio.sleep(0)
        together -= held
        budget.release(held)

    await asyncio.gather(*(body() for _ in range(20)))
    assert most == 10


async def test_a_body_larger_than_the_budget_takes_all_of_it() -> None:
    budget = BodyBudget(capacity=10, wait=SHORT)
    held = await budget.acquire(100)
    assert held == 10
    with pytest.raises(BodyBudgetExhaustedError):
        await budget.acquire(1)
    budget.release(held)
    assert await budget.acquire(1) == 1


async def test_a_waiter_that_leaves_lets_the_next_one_in() -> None:
    budget = BodyBudget(capacity=10, wait=timedelta(seconds=5))
    held = await budget.acquire(4)
    large = asyncio.create_task(budget.acquire(10))
    small = asyncio.create_task(budget.acquire(6))
    await asyncio.sleep(0)
    large.cancel()
    assert await small == 6
    budget.release(held)
    budget.release(6)
    assert await budget.acquire(10) == 10, "ушедший не оставил за собой бюджет"


async def test_a_turn_that_comes_as_the_waiter_leaves_is_given_back() -> None:
    budget = BodyBudget(capacity=10, wait=timedelta(seconds=5))
    held = await budget.acquire(10)
    waiting = asyncio.create_task(budget.acquire(10))
    await asyncio.sleep(0)
    waiting.cancel()
    budget.release(held)
    with pytest.raises(asyncio.CancelledError):
        await waiting
    assert await budget.acquire(10) == 10


class Probe:
    """An app with a buffering and a streaming route; the test decides when they answer."""

    def __init__(self, budget: BodyBudget) -> None:
        self.release = asyncio.Event()
        self.release.set()
        app = FastAPI()
        install_error_handlers(app)

        @app.post("/buffered")
        async def buffered(text: Annotated[str, Body(embed=True)]) -> int:
            await self.release.wait()
            return len(text)

        @app.post("/streamed")
        async def streamed(request: Request) -> int:
            return len(await read_body(request, 2 * MEGABYTE))

        app.add_middleware(BodyLimitMiddleware, max_bytes=4 * MEGABYTE, budget=budget)

        async def identified(scope: Scope, receive: Receive, send: Send) -> None:
            assign_request_id(scope)
            await app(scope, receive, send)

        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(identified),
            base_url="http://probe",
            headers={"Content-Type": "application/json"},
        )


def text_of(size: int) -> bytes:
    return b'{"text":"' + b"x" * size + b'"}'


async def chunks(size: int) -> AsyncIterator[bytes]:
    for _ in range(size // 65_536):
        yield b"x" * 65_536


async def test_a_large_body_waits_and_then_is_asked_to_come_back() -> None:
    probe = Probe(BodyBudget(capacity=3 * MEGABYTE, wait=SHORT))
    probe.release.clear()
    async with probe.client as client:
        first = asyncio.create_task(client.post("/buffered", content=text_of(2 * MEGABYTE)))
        await asyncio.sleep(0.02)
        refused = await client.post("/buffered", content=text_of(2 * MEGABYTE))
        assert refused.status_code == 503
        assert refused.headers["retry-after"] == "5"
        assert refused.json()["error"]["code"] == "service_unavailable"

        streamed = await client.post("/streamed", content=b"x" * 2 * MEGABYTE)
        assert (streamed.status_code, streamed.json()) == (200, 2 * MEGABYTE)
        probe.release.set()
        ordinary = await client.post("/buffered", content=text_of(1000))
        assert (ordinary.status_code, ordinary.json()) == (200, 1000)
        assert (await first).status_code == 200
        again = await client.post("/buffered", content=text_of(2 * MEGABYTE))
        assert again.status_code == 200, "бюджет возвращается вместе с ответом"


async def test_a_body_without_a_length_is_refused_as_too_large_not_as_malformed() -> None:
    probe = Probe(BodyBudget(wait=SHORT))
    async with probe.client as client:
        for path in ("/buffered", "/streamed"):
            answer = await client.post(path, content=chunks(5 * MEGABYTE))
            assert answer.status_code == 413
            assert answer.json()["error"]["code"] == "request_too_large"
        assert (await client.post("/buffered", content=text_of(10))).status_code == 200
