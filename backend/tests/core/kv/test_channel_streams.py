"""A listener survives quiet spells, misses nothing after it opened, and learns of a loss."""

import asyncio

import pytest
from redis.asyncio import Redis

from gorbusha.core.kv.channels import QUEUE_LIMIT, ChannelHub

CHANNEL = "gorbusha:test:stream"
WAIT = 3.0


async def test_a_quiet_spell_does_not_end_the_stream(valkey: Redis) -> None:
    async with ChannelHub(valkey).listen(CHANNEL) as events:
        for _ in range(2):
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(anext(events), 0.1)
        await valkey.publish(CHANNEL, b"after the pause")

        assert await asyncio.wait_for(anext(events), WAIT) == b"after the pause"


async def test_an_event_published_right_after_opening_arrives(valkey: Redis) -> None:
    hub = ChannelHub(valkey)
    for number in range(20):
        channel = f"{CHANNEL}:{number}"
        async with hub.listen(channel) as events:
            await valkey.publish(channel, b"first")

            assert await asyncio.wait_for(anext(events), WAIT) == b"first"


async def test_a_listener_too_slow_to_keep_up_is_told_instead_of_losing_events(
    valkey: Redis,
) -> None:
    async with ChannelHub(valkey).listen(CHANNEL) as events:
        for number in range(QUEUE_LIMIT + 1):
            await valkey.publish(CHANNEL, str(number))
        await asyncio.sleep(0.5)

        with pytest.raises(ConnectionError):
            await asyncio.wait_for(anext(events), WAIT)


async def test_a_listener_that_comes_while_a_broken_connection_closes_is_served(
    valkey: Redis,
) -> None:
    hub = ChannelHub(valkey)
    async with hub.listen(CHANNEL) as broken:
        # Сервер общий с другими прогонами: обрывается только соединение своей базы.
        own = str(valkey.connection_pool.connection_kwargs["db"])
        for client in await valkey.client_list(_type="pubsub"):
            if client["db"] == own:
                await valkey.client_kill_filter(_id=client["id"])
        with pytest.raises(ConnectionError):
            await asyncio.wait_for(anext(broken), WAIT)

        async with hub.listen(CHANNEL) as events:
            await valkey.publish(CHANNEL, b"again")

            assert await asyncio.wait_for(anext(events), WAIT) == b"again"
