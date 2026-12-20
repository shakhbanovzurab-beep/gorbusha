"""Fanout of messaging and order facts to the active people of one account."""

import structlog

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.notifications.application.payloads import FanoutPayload
from gorbusha.features.notifications.application.queue import PushQueue
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.message import NotificationMessage
from gorbusha.features.notifications.domain.texts import (
    message_received,
    order_status_message,
)
from gorbusha.features.workspaces.contracts import ACCOUNT_READER

log = structlog.stdlib.get_logger(__name__)


class Fanout:
    """Turns a queued fact into deliveries for every active member of the recipient account."""

    def __init__(self, transactions: Transactions, ports: PortDirectory, queue: PushQueue) -> None:
        self._transactions = transactions
        self._ports = ports
        self._queue = queue

    async def run(self, payload: FanoutPayload) -> int:
        """Enqueue one notification for each active member of the account, skipping exclusions."""
        async with self._transactions.begin(TenancyScope(), sweep=True) as session:
            members = await self._ports.get(ACCOUNT_READER).members(
                session, payload.recipient_org_id
            )
        recipients = [
            member.user_id for member in members if member.user_id != payload.exclude_user_id
        ]
        queued = 0
        for user_id in recipients:
            async with self._transactions.begin(TenancyScope(user_id)) as session:
                profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
                locale = None if profile is None else profile.language
                message = _message(payload, locale)
                if message is not None:
                    queued += await self._queue.enqueue_in_session(
                        session, user_id, message, payload.dedupe_key
                    )
        log.info(
            "Уведомление разослано участникам аккаунта",
            category=payload.category.value,
            recipients=len(recipients),
            queued=queued,
        )
        return queued


def _message(payload: FanoutPayload, locale: str | None) -> NotificationMessage | None:
    if payload.category is NotificationCategory.MESSAGES:
        return message_received(locale, payload.target_panel)
    if payload.category is NotificationCategory.ORDERS:
        return order_status_message(locale, payload.target_panel, payload.status or "updated")
    return None
