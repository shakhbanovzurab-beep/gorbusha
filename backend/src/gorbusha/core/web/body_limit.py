"""The application's own request-body cap (target architecture §13, defense in depth).

The edge already limits `/v1/` requests; a direct process or another reverse proxy must
not be able to make FastAPI buffer an unbounded body. Content-Length is checked before
reading and chunked bodies while they stream; an oversized request gets the standard
envelope with 413 before any handler runs.
"""

from http import HTTPStatus
from typing import Final

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from gorbusha.core.web.envelope import error_body, error_response
from gorbusha.core.web.request_ids import request_id_of

MAX_BODY_BYTES: Final = 32 * 1024 * 1024
CONTENT_LENGTH_HEADER: Final = b"content-length"


class RequestTooLargeError(Exception):
    """The body crossed the process's cap while streaming."""


class BodyLimitMiddleware:
    """Refuses HTTP bodies larger than `max_bytes` with 413 and the error envelope."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        if _declared_length(scope) > self._max_bytes:
            await self._refuse(scope, receive, send)
            return
        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self._max_bytes:
                    raise RequestTooLargeError
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self._app(scope, limited_receive, tracking_send)
        except RequestTooLargeError:
            if not started:
                await self._refuse(scope, receive, send)

    async def _refuse(self, scope: Scope, receive: Receive, send: Send) -> None:
        body = error_body("request_too_large", request_id_of(scope))
        response = error_response(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, body)
        await response(scope, receive, send)


def _declared_length(scope: Scope) -> int:
    for name, value in scope.get("headers", ()):
        if name.lower() == CONTENT_LENGTH_HEADER:
            try:
                return int(value.decode("ascii"))
            except UnicodeDecodeError, ValueError:
                return 0
    return 0
