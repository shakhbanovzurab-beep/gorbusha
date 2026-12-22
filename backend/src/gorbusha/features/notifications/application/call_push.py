"""Calls on devices with no cabinet open: ring, missed, over (ADR 0112).

Bound to messaging's `call_alerts` port. Queueing the task is all the caller waits for, and a
queue that is down costs the push, never the call. The three phases share one tag, so on a
device the missed call replaces the ringing card, and an answered call removes it.
"""

from datetime import UTC, datetime, timedelta
from typing import Final

import structlog

from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.messaging.contracts.call_alerts import CallAlert
from gorbusha.features.notifications.application.fanout import Fanout
from gorbusha.features.notifications.application.payloads import CallPushPayload
from gorbusha.features.notifications.application.tasks import CALL_PUSH
from gorbusha.features.notifications.domain.message import MAX_TITLE_LENGTH
from gorbusha.features.notifications.domain.texts import CallNotice, call_message

log = structlog.stdlib.get_logger(__name__)
# Пропущенный вызов нужен и через час, снятие карточки — пока она ещё может висеть.
LIFETIMES: Final = {"missed": timedelta(days=1), "over": timedelta(minutes=2)}


class CallPush:
    """Queues call alerts and turns them into one push per device."""

    def __init__(self, tasks: TaskSender, fanout: Fanout) -> None:
        self._tasks = tasks
        self._fanout = fanout

    async def notify(self, alert: CallAlert) -> None:
        """Queue the alert; a queue outage is logged and changes nothing for the call."""
        lifetime = LIFETIMES.get(alert.phase)
        payload = CallPushPayload(
            org_id=alert.recipient_org_id,
            recipient_org_id=alert.recipient_org_id,
            target_panel=alert.recipient_panel,
            call_id=alert.call_id,
            conversation_id=alert.conversation_id,
            caller_name=alert.caller_name[:MAX_TITLE_LENGTH],
            media=alert.media,
            phase=alert.phase,
            expires_at=alert.expires_at if lifetime is None else datetime.now(UTC) + lifetime,
        )
        try:
            await self._tasks.send(CALL_PUSH, payload)
        except TaskQueueUnavailableError:
            log.warning("Push о звонке не поставлен: очередь недоступна", phase=alert.phase)

    async def run(self, payload: CallPushPayload) -> int:
        """Enqueue the alert for every device of the account's people."""
        if payload.expires_at <= datetime.now(UTC):
            return 0
        notice = CallNotice(
            payload.call_id,
            payload.conversation_id,
            payload.caller_name,
            payload.media,
            payload.phase,
        )
        return await self._fanout.deliver(
            payload.recipient_org_id,
            lambda locale: call_message(locale, payload.target_panel, notice),
            f"call:{payload.call_id}:{payload.phase}",
            expires_at=payload.expires_at,
        )
