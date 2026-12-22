"""Fanout of messaging and order facts to the active people of one account."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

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
from gorbusha.features.workspaces.contracts.batches import PUBLIC_ACCOUNTS

log = structlog.stdlib.get_logger(__name__)


class Fanout:
    """Turns a queued fact into deliveries for every active member of the recipient account."""

    def __init__(self, transactions: Transactions, ports: PortDirectory, queue: PushQueue) -> None:
        self._transactions = transactions
        self._ports = ports
        self._queue = queue

    async def run(self, payload: FanoutPayload) -> int:
        """Enqueue one notification for each active member of the account, skipping exclusions."""
        sender = await self._sender(payload.sender_org_id)
        queued = await self.deliver(
            payload.recipient_org_id,
            lambda locale: _message(payload, locale, sender),
            payload.dedupe_key,
            exclude=payload.exclude_user_id,
        )
        log.info(
            "Уведомление разослано участникам аккаунта",
            category=payload.category.value,
            queued=queued,
        )
        return queued

    async def deliver(
        self,
        org_id: UUID,
        wording: Callable[[str | None], NotificationMessage | None],
        dedupe_key: str,
        *,
        exclude: UUID | None = None,
        expires_at: datetime | None = None,
    ) -> int:
        """Queue the message for each active member, worded in that person's language."""
        async with self._transactions.begin(TenancyScope(), sweep=True) as session:
            members = await self._ports.get(ACCOUNT_READER).members(session, org_id)
        queued = 0
        for user_id in [item.user_id for item in members if item.user_id != exclude]:
            async with self._transactions.begin(TenancyScope(user_id)) as session:
                profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
                message = wording(None if profile is None else profile.language)
                if message is not None:
                    queued += await self._queue.enqueue_in_session(
                        session, user_id, message, dedupe_key, expires_at
                    )
        return queued

    async def _sender(self, org_id: UUID | None) -> str:
        """The company a message came from; empty when it is not known."""
        if org_id is None:
            return ""
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            found = await self._ports.get(PUBLIC_ACCOUNTS).public_accounts(session, (org_id,))
        return found[org_id].name if org_id in found else ""


def _message(payload: FanoutPayload, locale: str | None, sender: str) -> NotificationMessage | None:
    if payload.category is NotificationCategory.MESSAGES:
        return message_received(locale, payload.target_panel, payload.conversation_id, sender)
    if payload.category is NotificationCategory.ORDERS:
        return order_status_message(locale, payload.target_panel, payload.status or "updated")
    return None
