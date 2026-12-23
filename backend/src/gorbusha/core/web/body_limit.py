"""The application's own request-body caps (target architecture §13, defense in depth).

The edge already limits `/v1/` requests; a direct process or another reverse proxy must
not be able to make FastAPI buffer an unbounded body. Content-Length is checked before
reading and chunked bodies while they stream; an oversized request gets the standard
envelope with 413 before any handler runs. Large bodies that FastAPI buffers also share
one memory budget (`body_budget.py`): a body that does not fit in time gets 503.

A route that takes the bare `Request` streams its body itself after its own checks, so it
holds no budget; `read_body` gives such a route a small body with a limit of its own.
"""

import gc
from http import HTTPStatus
from typing import Final

import structlog
from fastapi import HTTPException, Request
from fastapi.routing import APIRoute
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from gorbusha.core.web.body_budget import (
    BODY_WAIT,
    FREE_BODY_BYTES,
    BodyBudget,
    BodyBudgetExhaustedError,
)
from gorbusha.core.web.envelope import error_body, error_response
from gorbusha.core.web.request_ids import request_id_of

MAX_BODY_BYTES: Final = 32 * 1024 * 1024
CONTENT_LENGTH_HEADER: Final = b"content-length"
TRANSFER_ENCODING_HEADER: Final = b"transfer-encoding"
log = structlog.stdlib.get_logger(__name__)


class BodyRefusedError(HTTPException):
    """The body was not taken. FastAPI passes only an `HTTPException` through its body
    parsing; any other failure of a read becomes a 400 that blames the client."""


def _too_large() -> BodyRefusedError:
    return BodyRefusedError(HTTPStatus.CONTENT_TOO_LARGE, "request_too_large")


def _busy() -> BodyRefusedError:
    retry = {"Retry-After": str(round(BODY_WAIT.total_seconds()))}
    return BodyRefusedError(HTTPStatus.SERVICE_UNAVAILABLE, "service_unavailable", retry)


async def read_body(request: Request, limit: int) -> bytes:
    """The whole body of a route that parses it itself; 413 as soon as it passes `limit`."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise _too_large()
    return bytes(body)


class BodyLimitMiddleware:
    """Refuses bodies larger than `max_bytes` and bounds the memory large ones share."""

    def __init__(
        self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES, budget: BodyBudget | None = None
    ) -> None:
        self._app = app
        self._max_bytes = max_bytes
        self._budget = budget or BodyBudget()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        gate = _BodyGate(scope, self._max_bytes, self._budget)
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            gate.check_declared()
            await self._app(scope, lambda: gate.receive(receive), tracking_send)
        except BodyRefusedError as refusal:
            if not started:
                await _refuse(refusal, scope, receive, send)
        finally:
            gate.release()


class _BodyGate:
    """One request's body: its declared and its real length, and the budget it holds."""

    def __init__(self, scope: Scope, max_bytes: int, budget: BodyBudget) -> None:
        self._scope = scope
        self._max_bytes = max_bytes
        self._budget = budget
        self._expected = _expected_length(scope, max_bytes)
        self._received = 0
        self._held: int | None = None

    def check_declared(self) -> None:
        """Refuse an oversized body before anything of it is read."""
        if self._expected > self._max_bytes:
            raise _too_large()

    async def receive(self, receive: Receive) -> Message:
        """The next message of the body; the first one waits for the budget."""
        if self._held is None:
            # Первое чтение тела — уже после маршрутизации: видно, кто его читает.
            self._held = await self._admit()
        message = await receive()
        if message["type"] == "http.request":
            self._received += len(message.get("body", b""))
            if self._received > self._max_bytes:
                raise _too_large()
        return message

    def release(self) -> None:
        """Give the budget back once the request is over, however it ended.

        A request refused by validation leaves its body in a reference cycle: the error's
        traceback holds the request. The collector counts objects, not bytes, so a few such
        bodies would fill the process long before it runs. The young objects are collected
        here, which costs a few milliseconds and only after a large body.
        """
        if self._held:
            gc.collect(0)
            self._budget.release(self._held)

    async def _admit(self) -> int:
        """Hold the budget for a body FastAPI will buffer; zero for every other request."""
        route = self._scope.get("route")
        streamed = isinstance(route, APIRoute) and route.body_field is None
        if streamed or self._expected <= FREE_BODY_BYTES:
            return 0
        try:
            return await self._budget.acquire(self._expected)
        except BodyBudgetExhaustedError as error:
            log.warning("Память под большие тела занята: запрос отклонён", bytes=self._expected)
            raise _busy() from error


def _expected_length(scope: Scope, max_bytes: int) -> int:
    """The declared length; a chunked body may turn out as long as the cap allows."""
    headers = {name.lower(): value for name, value in scope.get("headers", ())}
    declared = headers.get(CONTENT_LENGTH_HEADER)
    if declared is None:
        return max_bytes if TRANSFER_ENCODING_HEADER in headers else 0
    return int(declared) if declared.isdigit() else 0


async def _refuse(refusal: BodyRefusedError, scope: Scope, receive: Receive, send: Send) -> None:
    body = error_body(refusal.detail, request_id_of(scope))
    response = error_response(refusal.status_code, body, refusal.headers)
    await response(scope, receive, send)
