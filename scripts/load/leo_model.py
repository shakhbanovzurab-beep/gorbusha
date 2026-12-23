"""A model provider's double for the load runs of Leo: OpenRouter's wire over loopback HTTP.

A request with no tool result yet gets one call of a real read of the shop, after the time
production's model takes to its first token. A request with one gets an answer in pieces of 10
tokens, ten a second: 800 tokens over 8 seconds, or as many as `--pieces` says. Titles and
summaries get a short text at once. It costs nothing and answers the same every time, so a run
measures the platform and never the provider.

    uv run python ../scripts/load/leo_model.py --port 18090

The stand's roles find it by `LOAD_MODEL_URL=http://127.0.0.1:18090/`.
"""

import argparse
import asyncio
import json
from typing import Any

from aiohttp import web

PIECE = "Выручка за неделю выросла, iPhone заканчивается. "
PAUSE = 0.1
FIRST_TOKEN = 0.8
PIECES = web.AppKey("pieces", int)
READS = web.AppKey("reads", bool)
QUERY = (
    "SELECT i.name, SUM(i.quantity) AS units, SUM(i.price * i.quantity) AS revenue"
    " FROM sale_items i JOIN sales s ON s.id = i.sale_id"
    " WHERE s.occurred_at >= now() - interval '30 days'"
    " GROUP BY i.name ORDER BY revenue DESC LIMIT 10"
)


def chunk(delta: dict[str, Any], finish: str | None = None) -> bytes:
    """One server-sent chunk of a streamed answer; the last one carries the usage."""
    body: dict[str, Any] = {
        "id": "gen-load", "model": "load/double",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }  # fmt: skip
    if finish is not None:
        body["usage"] = {"prompt_tokens": 9000, "completion_tokens": 800, "cost": 0.0004}
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n".encode()


async def chat(request: web.Request) -> web.StreamResponse:
    """`/chat/completions`: a tool call first, then a long answer."""
    asked = await request.json()
    if not asked.get("stream"):
        message = {"role": "assistant", "content": "Продажи за неделю"}
        usage = {"prompt_tokens": 300, "completion_tokens": 8, "cost": 0.00001}
        choice = {"index": 0, "message": message, "finish_reason": "stop"}
        return web.json_response(
            {"id": "gen-load", "model": asked["model"], "choices": [choice], "usage": usage}
        )
    reply = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
    await reply.prepare(request)
    await asyncio.sleep(FIRST_TOKEN)
    offered = {tool["function"]["name"] for tool in asked.get("tools", ()) if "function" in tool}
    read = any(message["role"] == "tool" for message in asked["messages"])
    if request.app[READS] and not read and "analytics__query" in offered:
        call = {
            "index": 0, "id": "call_load", "type": "function",
            "function": {"name": "analytics__query", "arguments": json.dumps({"sql": QUERY})},
        }  # fmt: skip
        await reply.write(chunk({"tool_calls": [call]}))
        await reply.write(chunk({}, "tool_calls"))
    else:
        for _ in range(request.app[PIECES]):
            await reply.write(chunk({"content": PIECE}))
            await asyncio.sleep(PAUSE)
        await reply.write(chunk({}, "stop"))
    await reply.write(b"data: [DONE]\n\n")
    await reply.write_eof()
    return reply


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18090)
    parser.add_argument("--pieces", type=int, default=80, help="the answer's length")
    parser.add_argument("--no-read", action="store_true", help="answer at once, call no tool")
    args = parser.parse_args()
    app = web.Application(client_max_size=8 * 1024 * 1024)
    app[PIECES], app[READS] = args.pieces, not args.no_read
    app.router.add_post("/chat/completions", chat)
    web.run_app(app, host="127.0.0.1", port=args.port, print=None)


if __name__ == "__main__":
    main()
