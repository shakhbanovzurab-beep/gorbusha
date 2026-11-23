"""The messaging slice as composition sees it (G4.2: conversations and messages)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.messaging.application.account_data import (
    MESSAGING_ACCOUNT_DATA,
    MessagingAccountData,
)
from gorbusha.features.messaging.application.attachment_releases import (
    MessageAttachmentReleases,
)
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.presence import Presence
from gorbusha.features.messaging.channels.http.conversations import (
    build_conversation_state_router,
    build_conversations_router,
)
from gorbusha.features.messaging.channels.http.messages import (
    build_message_actions_router,
    build_message_attachment_router,
    build_messages_router,
)
from gorbusha.features.messaging.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.infrastructure.records import MESSAGING_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The conversation and message routes; attachments and the socket follow."""
    presence = Presence(services.valkey)
    conversations = Conversations(services.transactions, services.ports, services.outbox, presence)
    releases = MessageAttachmentReleases(services.transactions, services.ports)
    messages = Messages(services.transactions, services.ports, services.outbox, releases)
    yield FeatureParts(
        http_routers=(
            build_conversations_router(conversations, services.transactions, services.ports),
            build_conversation_state_router(conversations, services.transactions, services.ports),
            build_messages_router(messages, services.transactions, services.ports),
            build_message_actions_router(
                messages, conversations, services.transactions, services.ports
            ),
            build_message_attachment_router(messages, services.transactions, services.ports),
        ),
        task_handlers=task_handlers(releases),
        periodic_jobs=PERIODIC_JOBS,
        provides=(
            ACCOUNT_DATA_HANDLERS.bind(MessagingAccountData(services.transactions, services.ports)),
        ),
    )


MESSAGING: Final = FeatureModule(
    name="messaging",
    build=build,
    models=MESSAGING_MODELS,
    events=MESSAGING_EVENTS,
    account_data=(MESSAGING_ACCOUNT_DATA,),
)
