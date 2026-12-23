"""Orders' live channel: account topics on Valkey and the cabinet's event stream.

A new order and a status change are published to the account topics of both sides after
the transaction commits; an open cabinet listens through `GET /v1/orders/events`. The topic
only speeds delivery up: the database is the source of truth, so a lost frame costs a
refetch, never a status.
"""

import asyncio
import json
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.channels import PUBLISH_SECONDS, ChannelHub
from gorbusha.core.kv.keys import build_key

HEARTBEAT: Final = timedelta(seconds=20)
log = structlog.stdlib.get_logger(__name__)


def account_topic(org_id: UUID) -> str:
    """The topic of one account: the status frames of every order it takes part in."""
    return build_key("orders", "account", str(org_id))


@dataclass(frozen=True, slots=True)
class OrderStatusChange:
    """One order moved to a new status, for the frame of both sides."""

    order_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    status: str
    payment: str


class OrderTopics:
    """Publishes order frames (created, status changed) and streams one account's frames."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey
        self._hub = ChannelHub(valkey)

    async def status_changed(self, change: OrderStatusChange) -> None:
        """Send one order's new status to the store and the supplier."""
        await self.statuses_changed((change,))

    async def statuses_changed(self, changes: Sequence[OrderStatusChange]) -> None:
        """Send every changed order to both of its sides; a failure only loses speed."""
        await self._publish("order.status_changed", changes)

    async def created(self, orders: Sequence[OrderStatusChange]) -> None:
        """Announce new orders to both sides: the supplier sees an order the moment it is sent."""
        await self._publish("order.created", orders)

    async def _publish(self, kind: str, changes: Sequence[OrderStatusChange]) -> None:
        if not changes:
            return
        try:
            async with (
                asyncio.timeout(PUBLISH_SECONDS),
                self._valkey.pipeline(transaction=False) as pipeline,
            ):
                for change in changes:
                    frame = {
                        "type": kind,
                        "order_id": str(change.order_id),
                        "status": change.status,
                        "payment": change.payment,
                    }
                    payload = json.dumps(frame, ensure_ascii=False)
                    for org_id in (change.store_org_id, change.supplier_org_id):
                        await pipeline.publish(account_topic(org_id), payload)
                await pipeline.execute()
        except RedisError, TimeoutError, OSError:
            log.warning("Кадр заказа не опубликован", kind=kind, orders=len(changes))

    async def stream(self, org_id: UUID) -> AsyncGenerator[dict[str, Any] | None]:
        """The account's frames; None at each heartbeat, so the edge keeps the stream open."""
        async with self._hub.listen(account_topic(org_id)) as events:
            yield {"type": "hello"}
            iterator = events.__aiter__()
            while True:
                try:
                    data = await asyncio.wait_for(anext(iterator), HEARTBEAT.total_seconds())
                except TimeoutError:
                    yield None
                    continue
                except StopAsyncIteration, ConnectionError:
                    return
                frame = _frame(data)
                if frame is not None:
                    yield frame


def _frame(data: object) -> dict[str, Any] | None:
    if not isinstance(data, bytes | str):
        return None
    try:
        parsed = json.loads(data)
    except ValueError:
        log.warning("Кадр заказа не разобран")
        return None
    return parsed if isinstance(parsed, dict) else None
