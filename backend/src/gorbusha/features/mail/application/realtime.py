"""Mail's live channel: account topics on Valkey and the cabinet's event stream (ADR 0100).

The sync and Leo publish a frame on the account's topic; each open cabinet listens through
`GET /v1/mail/events`. A topic only speeds delivery up: the database is the source of truth,
so a lost frame costs a refetch, never a message, and a reconnecting cabinet refetches.
While a stream is open the account counts as watched, and the watcher syncs it more often.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any, Final
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.channels import PUBLISH_SECONDS, ChannelHub
from gorbusha.core.kv.keys import build_key

HEARTBEAT: Final = timedelta(seconds=20)
WATCHED_TTL: Final = timedelta(seconds=90)
log = structlog.stdlib.get_logger(__name__)


def account_topic(org_id: UUID) -> str:
    return build_key("mail", "account", str(org_id))


def watched_key(org_id: UUID) -> str:
    return build_key("mail", "watched", str(org_id))


class MailTopics:
    """Publishes frames and tells whether a cabinet watches the account."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey
        self._hub = ChannelHub(valkey)

    async def publish(self, org_id: UUID, frame: dict[str, Any]) -> None:
        """Send a frame to every open cabinet of the account; a failure only loses speed."""
        try:
            async with asyncio.timeout(PUBLISH_SECONDS):
                await self._valkey.publish(
                    account_topic(org_id), json.dumps(frame, ensure_ascii=False)
                )
        except RedisError, TimeoutError, OSError:
            log.warning("Кадр почты не опубликован", frame_type=frame.get("type"))

    async def watched(self, org_id: UUID) -> bool:
        try:
            return bool(await self._valkey.exists(watched_key(org_id)))
        except RedisError, TimeoutError, OSError:
            return False

    async def stream(self, org_id: UUID) -> AsyncIterator[dict[str, Any] | None]:
        """The account's frames; None at each heartbeat, so the edge keeps the stream open."""
        async with self._hub.listen(account_topic(org_id)) as events:
            await self._mark(org_id)
            yield {"type": "hello"}
            iterator = events.__aiter__()
            while True:
                try:
                    data = await asyncio.wait_for(anext(iterator), HEARTBEAT.total_seconds())
                except TimeoutError:
                    await self._mark(org_id)
                    yield None
                    continue
                except StopAsyncIteration, ConnectionError:
                    return
                frame = _frame(data)
                if frame is not None:
                    yield frame

    async def _mark(self, org_id: UUID) -> None:
        try:
            await self._valkey.set(
                watched_key(org_id), "1", px=int(WATCHED_TTL.total_seconds() * 1000)
            )
        except RedisError, TimeoutError, OSError:
            log.warning("Отметка открытой почты не записана", org_id=str(org_id))


def _frame(data: object) -> dict[str, Any] | None:
    if not isinstance(data, bytes | str):
        return None
    try:
        parsed = json.loads(data)
    except ValueError:
        log.warning("Кадр почты не разобран")
        return None
    return parsed if isinstance(parsed, dict) else None
