"""A person's request does not wait for a live frame while Valkey is silent."""

import time
import uuid
from collections.abc import Awaitable, Callable

import pytest
from redis.asyncio import Redis

from gorbusha.core.kv.channels import PUBLISH_SECONDS
from gorbusha.core.kv.connection import connect_redis
from gorbusha.features.mail.application.realtime import MailTopics
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.orders.application.realtime import OrderStatusChange, OrderTopics
from tests.core.kv.outages import redis_url, silent_server

ORG = uuid.uuid4()


async def order_frame(valkey: Redis) -> None:
    change = OrderStatusChange(uuid.uuid4(), ORG, uuid.uuid4(), "packed", "pending")
    await OrderTopics(valkey).status_changed(change)


async def message_frame(valkey: Redis) -> None:
    await MessageTopics(valkey).presence({uuid.uuid4()}, ORG, online=True)


async def mail_frame(valkey: Redis) -> None:
    await MailTopics(valkey).publish(ORG, {"type": "mail.sent"})


@pytest.mark.parametrize("publish", [order_frame, message_frame, mail_frame])
async def test_a_frame_gives_up_soon(publish: Callable[[Redis], Awaitable[None]]) -> None:
    async with silent_server() as port:
        client = connect_redis(redis_url(port), "gorbusha-tests")
        started = time.monotonic()

        await publish(client)

        assert time.monotonic() - started < PUBLISH_SECONDS * 3
        await client.aclose()
