"""`/v1/ws/messaging`: tickets, delivery, receipts, typing and presence (G4.4)."""

import asyncio
import json
import uuid
from typing import Any

from redis.asyncio import Redis
from websockets.asyncio.client import ClientConnection, connect

from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.ws_bench import CABINET, WsBench


async def joined(
    bench: WsBench, user: uuid.UUID, org: uuid.UUID
) -> tuple[ClientConnection, list[dict[str, Any]]]:
    """A socket after `hello`, with the frames it answered."""
    socket = await connect(bench.url, origin=CABINET)
    await socket.send(
        json.dumps(
            {"type": "hello", "v": 1, "token": await bench.ticket(user), "account_id": str(org)}
        )
    )
    hello = json.loads(await socket.recv())
    return socket, [hello]


async def until(socket: ClientConnection, kind: str, wait: float = 10) -> dict[str, Any]:
    """The next frame of this kind, skipping the others."""
    async with asyncio.timeout(wait):
        while True:
            frame = json.loads(await socket.recv())
            if frame.get("type") == kind:
                return dict(frame)


async def subscribed(socket: ClientConnection, conversation: uuid.UUID) -> None:
    await socket.send(
        json.dumps({"type": "subscribe", "conversation_id": str(conversation), "after_seq": 0})
    )
    assert (await until(socket, "subscribed"))["conversation_id"] == str(conversation)


async def test_two_sockets_exchange_messages_receipts_and_typing(ws_bench: WsBench) -> None:
    store, store_frames = await joined(ws_bench, ws_bench.store_user, ws_bench.store_org)
    try:
        await subscribed(store, ws_bench.conversation)
        supplier, _ = await joined(ws_bench, ws_bench.supplier_user, ws_bench.supplier_org)
        presence = await until(store, "presence")
        await subscribed(supplier, ws_bench.conversation)

        for index in (1, 2):
            await store.send(
                json.dumps(
                    {
                        "type": "send",
                        "conversation_id": str(ws_bench.conversation),
                        "client_id": f"c-{index}",
                        "kind": "text",
                        "body": {"text": f"m{index}"},
                    }
                )
            )
        first = await until(store, "message")
        second = await until(store, "message")
        supplier_first = await until(supplier, "message")
        supplier_second = await until(supplier, "message")
        await supplier.send(
            json.dumps({"type": "read", "conversation_id": str(ws_bench.conversation), "seq": 2})
        )
        receipt = await until(store, "read")
        await supplier.send(
            json.dumps({"type": "typing", "conversation_id": str(ws_bench.conversation)})
        )
        typing = await until(store, "typing")
        await supplier.close()
        offline = await until(store, "presence")
    finally:
        await store.close()

    assert store_frames[0]["type"] == "hello"
    assert (presence["account_id"], presence["online"]) == (
        str(ws_bench.supplier_org),
        True,
    )
    assert (first["message"]["seq"], second["message"]["seq"]) == (1, 2)
    assert (supplier_first["message"]["seq"], supplier_second["message"]["seq"]) == (1, 2)
    assert first["message"]["body"] == {"text": "m1"}
    assert receipt["seq"] == 2
    assert receipt["account_id"] == str(ws_bench.supplier_org)
    assert typing["account_id"] == str(ws_bench.supplier_org)
    assert (offline["account_id"], offline["online"]) == (
        str(ws_bench.supplier_org),
        False,
    )
    assert await ws_bench.presence.online(ws_bench.store_org, [ws_bench.supplier_org]) == {
        ws_bench.supplier_org: False
    }


async def test_a_ticket_works_once_and_a_foreign_conversation_is_refused(
    ws_bench: WsBench, valkey: Redis
) -> None:
    ticket = await ws_bench.ticket(ws_bench.store_user)
    assert await ws_bench.tickets.consume(ticket) is not None
    assert await ws_bench.tickets.consume(ticket) is None

    other_org = ws_bench.messaging.accounts.add("Другой магазин", AccountKind.STORE)
    other_user = uuid.uuid4()
    ws_bench.messaging.accounts.join(other_user, other_org)
    socket, _ = await joined(ws_bench, other_user, other_org)
    try:
        await socket.send(
            json.dumps({"type": "subscribe", "conversation_id": str(ws_bench.conversation)})
        )
        error = await until(socket, "error")
    finally:
        await socket.close()
    assert error["code"] == "conversation_not_found"
    del valkey


async def test_a_socket_hears_a_conversation_it_never_subscribed_to(ws_bench: WsBench) -> None:
    supplier, _ = await joined(ws_bench, ws_bench.supplier_user, ws_bench.supplier_org)
    store, _ = await joined(ws_bench, ws_bench.store_user, ws_bench.store_org)
    try:
        await store.send(
            json.dumps(
                {
                    "type": "send",
                    "conversation_id": str(ws_bench.conversation),
                    "client_id": "first",
                    "kind": "text",
                    "body": {"text": "Здравствуйте"},
                }
            )
        )
        heard = await until(supplier, "message")
        await store.send(
            json.dumps({"type": "typing", "conversation_id": str(ws_bench.conversation)})
        )
        typing = await until(supplier, "typing")
    finally:
        await store.close()
        await supplier.close()

    assert heard["conversation_id"] == str(ws_bench.conversation)
    assert heard["message"]["body"] == {"text": "Здравствуйте"}
    assert typing["account_id"] == str(ws_bench.store_org)


async def test_call_signals_reach_the_other_side_with_the_callers_name(ws_bench: WsBench) -> None:
    supplier, _ = await joined(ws_bench, ws_bench.supplier_user, ws_bench.supplier_org)
    store, _ = await joined(ws_bench, ws_bench.store_user, ws_bench.store_org)
    call_id = str(uuid.uuid4())
    try:
        await store.send(
            json.dumps(
                {
                    "type": "call.invite",
                    "conversation_id": str(ws_bench.conversation),
                    "call_id": call_id,
                    "media": "audio",
                    "sdp": "v=0",
                }
            )
        )
        invite = await until(supplier, "call.invite")
    finally:
        await store.close()
        await supplier.close()

    assert (invite["call_id"], invite["from"]) == (call_id, str(ws_bench.store_org))
    assert invite["from_name"] == "Техномир"
    assert invite["sdp"] == "v=0"


async def test_typing_and_calls_into_a_foreign_conversation_are_refused(
    ws_bench: WsBench,
) -> None:
    other_org = ws_bench.messaging.accounts.add("Чужой магазин", AccountKind.STORE)
    other_user = uuid.uuid4()
    ws_bench.messaging.accounts.join(other_user, other_org)
    socket, _ = await joined(ws_bench, other_user, other_org)
    try:
        await socket.send(
            json.dumps({"type": "typing", "conversation_id": str(ws_bench.conversation)})
        )
        typing = await until(socket, "error")
        await socket.send(
            json.dumps(
                {
                    "type": "call.invite",
                    "conversation_id": str(ws_bench.conversation),
                    "call_id": str(uuid.uuid4()),
                    "sdp": "v=0",
                }
            )
        )
        call = await until(socket, "error")
    finally:
        await socket.close()

    assert typing["code"] == call["code"] == "conversation_not_found"


async def test_a_blocked_conversation_cannot_be_called(ws_bench: WsBench) -> None:
    supplier = Actor(ws_bench.supplier_org, ws_bench.supplier_user, AccountKind.SUPPLIER)
    await ws_bench.messaging.conversations.block(supplier, ws_bench.conversation, blocked=True)
    store, _ = await joined(ws_bench, ws_bench.store_user, ws_bench.store_org)
    try:
        await store.send(
            json.dumps(
                {
                    "type": "call.invite",
                    "conversation_id": str(ws_bench.conversation),
                    "call_id": str(uuid.uuid4()),
                    "sdp": "v=0",
                }
            )
        )
        refused = await until(store, "call.refused")
    finally:
        await store.close()

    assert refused["code"] == "conversation_blocked"
