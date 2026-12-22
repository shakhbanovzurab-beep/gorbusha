"""A call over two real sockets: late devices, the winner, the outcome (ADR 0112)."""

import json
import uuid

from websockets.asyncio.client import ClientConnection, connect

from tests.features.messaging.test_ws import joined, until
from tests.features.messaging.ws_bench import CABINET, WsBench

COMMIT = "ab" * 32
NONCE = "cd" * 16


async def say(
    socket: ClientConnection, bench: WsBench, kind: str, call_id: str, **more: object
) -> None:
    ids = {"type": kind, "conversation_id": str(bench.conversation), "call_id": call_id}
    await socket.send(json.dumps({**ids, **more}))


async def answering(bench: WsBench) -> ClientConnection:
    """A device of the called account opened after the ring, as one from a push does."""
    socket = await connect(bench.url, origin=CABINET)
    hello = {
        "type": "hello",
        "v": 1,
        "token": await bench.ticket(bench.supplier_user),
        "account_id": str(bench.supplier_org),
        "calls": True,
    }
    await socket.send(json.dumps(hello))
    await until(socket, "hello")
    return socket


async def test_a_device_opened_by_a_push_answers_and_the_other_one_is_refused(
    ws_bench: WsBench,
) -> None:
    call_id = str(uuid.uuid4())
    store, _ = await joined(ws_bench, ws_bench.store_user, ws_bench.store_org)
    opened = [store]
    try:
        await say(
            store, ws_bench, "call.invite", call_id, sdp="offer", media="video", commit=COMMIT
        )
        await until(store, "call.invite")
        await say(store, ws_bench, "call.ice", call_id, candidate={"candidate": "c", "x": "no"})
        await until(store, "call.ice")
        phone = await answering(ws_bench)
        opened.append(phone)
        invite, ice = await until(phone, "call.invite"), await until(phone, "call.ice")
        laptop = await answering(ws_bench)
        opened.append(laptop)

        await say(phone, ws_bench, "call.answer", call_id, sdp="a", device="phone", nonce=NONCE)
        answer = await until(store, "call.answer")
        elsewhere = await until(laptop, "call.answer")
        await say(laptop, ws_bench, "call.answer", call_id, sdp="b", device="laptop")
        refused = await until(laptop, "call.refused")
        await say(store, ws_bench, "call.restart", call_id, sdp="again")
        restart = await until(phone, "call.restart")
        await say(phone, ws_bench, "call.end", call_id)
        end = await until(store, "call.end")
        line = await until(store, "message")
    finally:
        for socket in opened:
            await socket.close()

    assert (invite["sdp"], invite["media"], invite["commit"]) == ("offer", "video", COMMIT)
    assert ice["candidate"] == {"candidate": "c"}
    assert (answer["device"], answer["nonce"]) == ("phone", NONCE)
    assert elsewhere["device"] == "phone"
    assert (refused["call_id"], refused["code"]) == (call_id, "call_taken")
    assert restart["sdp"] == "again"
    assert end["outcome"] == "ended"
    assert line["message"]["sender"]["account_id"] == str(ws_bench.store_org)
    assert line["message"]["body"]["status"] == "ended"


async def test_a_declined_call_and_an_unknown_one(ws_bench: WsBench) -> None:
    call_id = str(uuid.uuid4())
    store, _ = await joined(ws_bench, ws_bench.store_user, ws_bench.store_org)
    supplier, _ = await joined(ws_bench, ws_bench.supplier_user, ws_bench.supplier_org)
    try:
        await say(store, ws_bench, "call.invite", call_id, sdp="offer")
        await until(supplier, "call.invite")
        await say(supplier, ws_bench, "call.decline", call_id)
        declined = await until(store, "call.decline")
        await say(supplier, ws_bench, "call.answer", str(uuid.uuid4()), sdp="a", device="phone")
        unknown = await until(supplier, "call.refused")
        await say(store, ws_bench, "call.invite", str(uuid.uuid4()), sdp="x" * 20_001)
        too_long = await until(store, "error")
    finally:
        await store.close()
        await supplier.close()

    assert (declined["outcome"], declined["duration"]) == ("declined", 0)
    assert unknown["code"] == "call_over"
    assert too_long["code"] == "bad_frame"
