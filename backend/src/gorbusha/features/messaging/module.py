"""The messaging slice as composition sees it (G4.2: conversations and messages)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import httpx

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.meetings.contracts.relay_servers import RELAY_SERVERS
from gorbusha.features.messaging.application.account_data import (
    MESSAGING_ACCOUNT_DATA,
    MessagingAccountData,
)
from gorbusha.features.messaging.application.attachment_releases import (
    MessageAttachmentReleases,
)
from gorbusha.features.messaging.application.calls import Calls
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.message_changes import MessageChanges
from gorbusha.features.messaging.application.message_files import MessageFiles
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.presence import Presence
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.application.receipts import Receipts
from gorbusha.features.messaging.application.seal_sweep import SealSweep
from gorbusha.features.messaging.application.tickets import Tickets
from gorbusha.features.messaging.application.transcripts import MessageTranscripts, SpeechParts
from gorbusha.features.messaging.channels.agent_oversight import (
    OVERSIGHT_MESSAGING_TOOLS,
    oversight_messaging_tools,
)
from gorbusha.features.messaging.channels.agent_specs import MESSAGING_TOOLS
from gorbusha.features.messaging.channels.agent_tools import messaging_tools
from gorbusha.features.messaging.channels.agent_write_to import WRITE_TO, write_to_tool
from gorbusha.features.messaging.channels.http.calls import build_calls_router
from gorbusha.features.messaging.channels.http.changes import build_changes_router
from gorbusha.features.messaging.channels.http.conversations import (
    build_conversation_state_router,
    build_conversations_router,
)
from gorbusha.features.messaging.channels.http.messages import (
    build_message_actions_router,
    build_message_attachment_router,
    build_messages_router,
)
from gorbusha.features.messaging.channels.http.tickets import build_tickets_router
from gorbusha.features.messaging.channels.http.transcripts import build_transcripts_router
from gorbusha.features.messaging.channels.tasks import DUE_SOURCES, PERIODIC_JOBS, task_handlers
from gorbusha.features.messaging.channels.ws import build_ws_router
from gorbusha.features.messaging.channels.ws_session import (
    MessagingSessions,
    SessionParts,
)
from gorbusha.features.messaging.contracts.call_alerts import CALL_ALERTS
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.infrastructure.call_records import MESSENGER_MODELS
from gorbusha.features.messaging.infrastructure.call_signals import CallSignals
from gorbusha.features.messaging.infrastructure.sealing import BodySeal
from gorbusha.features.messaging.settings import MessagingSettings
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS

DOWNLOAD_TIMEOUT: Final = httpx.Timeout(30.0, connect=5.0)


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The conversation and message routes; attachments and the socket follow."""
    presence = Presence(services.valkey)
    topics = MessageTopics(services.valkey)
    crypto = services.settings.crypto
    ring = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    seal = BodySeal(ring, enabled=crypto.message_bodies_sealed)
    parts = MessagingParts(services.transactions, services.ports, services.outbox, topics, seal)
    conversations = Conversations(parts, presence)
    tickets = Tickets(services.valkey)
    releases = MessageAttachmentReleases(services.transactions, services.ports)
    messages = Messages(parts, releases)
    receipts = Receipts(parts)
    calls = Calls(parts, messages, conversations, CallSignals(services.valkey))
    sweep = SealSweep(services.transactions, seal, rotating=bool(crypto.fernet_keys_previous))
    sessions = MessagingSessions(
        SessionParts(
            services.transactions,
            services.ports,
            conversations,
            messages,
            receipts,
            calls,
            presence,
            topics,
            services.valkey,
            tickets,
        )
    )
    model = services.settings.features.get(MessagingSettings).messaging_transcribe_model
    route = ModelRoute(ModelRef(Provider.OPENROUTER, model))
    # Клиент скачивания записи для расшифровки: живёт, пока живёт срез.
    async with httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT, follow_redirects=False) as http:
        transcripts = MessageTranscripts(
            parts,
            MessageFiles(services.transactions, services.ports),
            SpeechParts(services.ai, route, http),
        )
        yield FeatureParts(
            http_routers=(
                build_tickets_router(tickets, services.ports),
                build_conversations_router(conversations, services.transactions, services.ports),
                build_conversation_state_router(
                    conversations, receipts, services.transactions, services.ports
                ),
                # До маршрутов одного сообщения: `changes` иначе прочитался бы как его номер.
                build_changes_router(MessageChanges(parts), services.transactions, services.ports),
                build_calls_router(services.transactions, services.ports),
                build_messages_router(messages, services.transactions, services.ports),
                build_message_actions_router(
                    messages, conversations, services.transactions, services.ports
                ),
                build_message_attachment_router(messages, services.transactions, services.ports),
                build_transcripts_router(transcripts, services.transactions, services.ports),
            ),
            ws_routers=(build_ws_router(services.sockets, sessions),),
            agent_tools=_agent_tools(services, conversations, messages),
            task_handlers=task_handlers(releases, sweep, calls),
            due_sources=DUE_SOURCES,
            periodic_jobs=PERIODIC_JOBS,
            provides=(
                ACCOUNT_DATA_HANDLERS.bind(
                    MessagingAccountData(services.transactions, services.ports, seal=seal)
                ),
            ),
        )


def _agent_tools(
    services: CoreServices, conversations: Conversations, messages: Messages
) -> tuple[AgentTool, ...]:
    """Leo's `messages` toolset, a message to new counterparts included (ADR 0098), bound."""
    items = ActionItems(services.effects, services.outbox)
    parts = (services.ports, services.transactions, items)
    return (
        *messaging_tools(conversations, messages, *parts),
        write_to_tool((conversations, messages, items), services.transactions, services.ports),
        *oversight_messaging_tools(
            (conversations, messages), services.transactions, services.ports
        ),
    )


MESSAGING: Final = FeatureModule(
    name="messaging",
    build=build,
    models=MESSENGER_MODELS,
    events=MESSAGING_EVENTS,
    account_data=(MESSAGING_ACCOUNT_DATA,),
    agent_tools=(*MESSAGING_TOOLS, WRITE_TO, *OVERSIGHT_MESSAGING_TOOLS),
    settings=(MessagingSettings,),
    requires=(PUBLIC_ACCOUNTS, ACCOUNT_AVATAR_URLS, CALL_ALERTS, RELAY_SERVERS),
)
