"""The application body cap: declared or streamed oversize gets 413 before a handler runs."""

import json

from starlette.types import Message, Receive, Scope, Send

from gorbusha.core.web.body_limit import BodyLimitMiddleware
from gorbusha.core.web.request_ids import assign_request_id
from tests.core.web.asgi import asgi_scope, discard


async def next_message() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}


async def test_a_declared_length_over_the_cap_is_refused_without_calling_the_app() -> None:
    called = False

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal called
        called = True
        del scope, receive, send

    scope = asgi_scope("POST", "/v1/probe", headers=((b"content-length", b"9"),))
    assign_request_id(scope)
    messages: list[Message] = []

    async def send(message: Message) -> None:
        messages.append(message)

    await BodyLimitMiddleware(app, max_bytes=8)(scope, next_message, send)

    body = json.loads(
        b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    )
    assert called is False
    assert messages[0]["status"] == 413
    assert body["error"]["code"] == "request_too_large"
    assert body["error"]["request_id"] == scope["gorbusha.request_id"]


async def test_a_chunked_body_over_the_cap_is_refused_before_the_response_start() -> None:
    started = False
    delivered = 0

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal delivered, started
        del scope
        while True:
            message = await receive()
            delivered += len(message.get("body", b""))
            if not message.get("more_body"):
                break
        started = True
        await send({"type": "http.response.start", "status": 200, "headers": []})

    chunks = iter((b"1234", b"5678", b"9"))

    async def receive() -> Message:
        chunk = next(chunks, None)
        if chunk is None:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": chunk, "more_body": chunk != b"9"}

    scope = asgi_scope("POST", "/v1/probe")
    assign_request_id(scope)
    messages: list[Message] = []

    async def send(message: Message) -> None:
        messages.append(message)

    await BodyLimitMiddleware(app, max_bytes=8)(scope, receive, send)

    assert started is False
    assert delivered == 8
    body = json.loads(
        b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    )
    assert messages[0]["type"] == "http.response.start"
    assert messages[0]["status"] == 413
    assert body["error"]["code"] == "request_too_large"


async def test_a_websocket_or_small_request_reaches_the_app() -> None:
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        del receive, send
        seen.append(scope["type"])

    await BodyLimitMiddleware(app, max_bytes=8)({"type": "websocket"}, next_message, discard)
    small = asgi_scope("POST", "/v1/probe")
    await BodyLimitMiddleware(app, max_bytes=8)(small, next_message, discard)

    assert seen == ["websocket", "http"]
