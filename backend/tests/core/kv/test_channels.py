"""One multiplexed channel hub fans a published frame out to every local listener."""

import asyncio

from redis.asyncio import Redis

from gorbusha.core.kv.channels import ChannelHub


async def test_a_message_reaches_every_local_listener(valkey: Redis) -> None:
    channel = "gorbusha:test:fanout"
    hub = ChannelHub(valkey)
    async with hub.listen(channel) as first, hub.listen(channel) as second:
        streams = (first.__aiter__(), second.__aiter__())
        # The hub subscribes on its own connection before publishing reaches it.
        await asyncio.sleep(0.2)
        await valkey.publish(channel, b"frame")
        got = await asyncio.wait_for(asyncio.gather(*(anext(stream) for stream in streams)), 3.0)
    assert [value.decode() if isinstance(value, bytes) else value for value in got] == [
        "frame",
        "frame",
    ]
