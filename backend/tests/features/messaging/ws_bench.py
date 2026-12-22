"""A real uvicorn messaging socket over the slot's database and Valkey (G4.4)."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

import pytest_asyncio
from fastapi import FastAPI
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from websockets.typing import Origin

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.runtime.servers import HttpServer, server_config
from gorbusha.core.web.sockets import SocketGateway, SocketMetrics
from gorbusha.features.messaging.application.attachment_releases import MessageAttachmentReleases
from gorbusha.features.messaging.application.calls import Calls
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.presence import Presence
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.application.receipts import Receipts
from gorbusha.features.messaging.application.tickets import Tickets
from gorbusha.features.messaging.channels.ws import build_ws_router
from gorbusha.features.messaging.channels.ws_session import ROUTE, MessagingSessions, SessionParts
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.infrastructure.call_signals import CallSignals
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.messaging.bench import Messaging, seal_with_test_key
from tests.harness.process_environ import LOOPBACK, loopback_socket

CABINET: Final = Origin("https://gorbusha.example")
DRAIN: Final = timedelta(seconds=5)


@dataclass(frozen=True, slots=True)
class WsBench:
    """The socket address, the participants and the live slice."""

    url: str
    messaging: Messaging
    store_org: uuid.UUID
    supplier_org: uuid.UUID
    store_user: uuid.UUID
    supplier_user: uuid.UUID
    conversation: uuid.UUID
    tickets: Tickets
    presence: Presence
    messages: Messages

    def token(self, user: uuid.UUID) -> str:
        return f"person:{user}"

    async def ticket(self, user: uuid.UUID) -> str:
        return await self.tickets.issue(self.token(user))


@pytest_asyncio.fixture
async def ws_bench(messaging: Messaging, valkey: Redis) -> AsyncIterator[WsBench]:
    """The gateway over the messaging bench, with real Valkey topics and presence."""
    store = messaging.accounts.add("Техномир", AccountKind.STORE)
    supplier = messaging.accounts.add("Поставщик", AccountKind.SUPPLIER)
    store_user, supplier_user = uuid.uuid4(), uuid.uuid4()
    messaging.accounts.join(store_user, store)
    messaging.accounts.join(supplier_user, supplier)
    messaging.profiles.names_by_id[store_user] = "Анна"
    messaging.profiles.names_by_id[supplier_user] = "Ирина"
    conversation = await messaging.conversation(store, supplier, store_user)

    presence = Presence(valkey)
    topics = MessageTopics(valkey)
    releases = MessageAttachmentReleases(messaging.db.transactions, messaging.ports)
    outbox = EventOutbox(EventTypes(MESSAGING_EVENTS))
    parts = MessagingParts(
        messaging.db.transactions, messaging.ports, outbox, topics, seal_with_test_key()
    )
    conversations = Conversations(parts, presence)
    messages = Messages(parts, releases)
    tickets = Tickets(valkey)
    sessions = MessagingSessions(
        SessionParts(
            messaging.db.transactions,
            messaging.ports,
            conversations,
            messages,
            Receipts(parts),
            Calls(parts, messages, conversations, CallSignals(valkey)),
            presence,
            topics,
            valkey,
            tickets,
        )
    )
    gateway = SocketGateway(frozenset({str(CABINET)}), 16, SocketMetrics(CollectorRegistry()))
    app = FastAPI()
    app.include_router(build_ws_router(gateway, sessions))
    config = server_config(app, trusted_proxies=None, drain=DRAIN, websockets=True)
    server = HttpServer("ws-messaging", config, LOOPBACK, 0)
    port = await server.start()
    try:
        yield WsBench(
            loopback_socket(port, ROUTE),
            messaging,
            store,
            supplier,
            store_user,
            supplier_user,
            conversation,
            tickets,
            presence,
            messages,
        )
    finally:
        await server.stop()
