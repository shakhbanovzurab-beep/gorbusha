"""Presence is an account's key that lasts until its last socket leaves (G4.5)."""

import uuid

from redis.asyncio import Redis

from gorbusha.features.messaging.application.presence import ONLINE_TTL_SECONDS, Presence


async def test_presence_survives_until_the_last_socket_leaves(valkey: Redis) -> None:
    presence = Presence(valkey)
    org, user = uuid.uuid4(), uuid.uuid4()

    assert await presence.online(org, [org]) == {org: False}
    assert await presence.joined(org, user) is True
    assert await presence.joined(org, user) is False
    assert await presence.online(org, [org]) == {org: True}
    ttl = await valkey.ttl(f"gorbusha:messaging:online:{org}")
    assert 0 < ttl <= ONLINE_TTL_SECONDS

    assert await presence.left(org) is False
    assert await presence.online(org, [org]) == {org: True}
    assert await presence.left(org) is True
    assert await presence.online(org, [org]) == {org: False}
