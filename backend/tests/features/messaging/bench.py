"""Messaging over the slot's database with the ports the routes read (G4.2)."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest_asyncio

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts.held_objects import (
    HELD_OBJECTS,
    HeldObject,
    HeldObjects,
    ObjectLink,
)
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AUTHENTICATOR,
    AccountProfileReader,
)
from gorbusha.features.identity.contracts.avatars import AVATAR_URLS, AvatarUrlReader
from gorbusha.features.messaging.application.attachment_releases import (
    MessageAttachmentReleases,
)
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.infrastructure.records import Conversation
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    AccountReader,
    PublicAccountReader,
    Viewer,
)
from gorbusha.features.workspaces.contracts.batches import (
    ACCOUNT_AVATAR_URLS,
    PUBLIC_ACCOUNTS,
    AccountAvatarReader,
    PublicAccountsReader,
)
from tests.features.billing.people_bench import BearerOfTheTest
from tests.features.messaging.readers import Accounts, Profiles
from tests.harness.database_access import DatabaseAccess


class Held:
    """In-memory objects files would hold, sign and give back."""

    def __init__(self) -> None:
        self.objects: dict[uuid.UUID, HeldObject] = {}
        self.released: list[uuid.UUID] = []
        self.prepared: list[uuid.UUID] = []

    def add(
        self,
        held_id: uuid.UUID,
        name: str = "Схема.pdf",
        content_type: str = "application/pdf",
        size: int = 10,
    ) -> HeldObject:
        item = HeldObject(
            id=held_id,
            filename=name,
            content_type=content_type,
            size_bytes=size,
            image=content_type.startswith("image/"),
        )
        self.objects[held_id] = item
        return item

    async def limit(self, home: Home, user_id: uuid.UUID) -> int | None:
        del home, user_id
        return None

    async def from_upload(
        self, session: object, upload_id: uuid.UUID, purpose: object
    ) -> HeldObject:
        del session, purpose
        if upload_id not in self.objects:
            self.add(upload_id)
        return self.objects[upload_id]

    async def from_file(
        self, session: object, viewer: Viewer, file_id: uuid.UUID, hold: object
    ) -> HeldObject:
        del session, viewer, hold
        if file_id not in self.objects:
            self.add(file_id, "Файл.png", "image/png")
        return self.objects[file_id]

    async def release(self, session: object, held_ids: Collection[uuid.UUID]) -> tuple[str, ...]:
        del session
        self.released.extend(held_ids)
        return ()

    async def discard(self, home: Home, keys: Collection[str]) -> None:
        del home, keys

    async def links(
        self, scope: object, held_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, ObjectLink]:
        del scope
        return {
            held_id: ObjectLink(
                url=f"https://files.test/{held_id}",
                expires_at=datetime.now(UTC) + timedelta(minutes=15),
            )
            for held_id in held_ids
        }

    async def prepare(self, home: Home, held_ids: Collection[uuid.UUID]) -> None:
        del home
        self.prepared.extend(held_ids)


class Topics:
    """The frames a test's publishes carried."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, object]] = []

    async def message(self, conversation_id: uuid.UUID, facts: object) -> None:
        self.frames.append(("message", (conversation_id, facts)))

    async def updated(self, conversation_id: uuid.UUID, facts: object) -> None:
        self.frames.append(("updated", (conversation_id, facts)))

    async def deleted(self, conversation_id: uuid.UUID, ids: object) -> None:
        self.frames.append(("deleted", (conversation_id, ids)))

    async def pinned(self, conversation_id: uuid.UUID, message_id: object) -> None:
        self.frames.append(("pinned", (conversation_id, message_id)))

    async def read(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, org_id: uuid.UUID, seq: int
    ) -> None:
        self.frames.append(("read", (conversation_id, user_id, org_id, seq)))

    async def typing(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, org_id: uuid.UUID
    ) -> None:
        self.frames.append(("typing", (conversation_id, user_id, org_id)))

    async def presence(self, conversation_ids: object, org_id: uuid.UUID, *, online: bool) -> None:
        self.frames.append(("presence", (conversation_ids, org_id, online)))


class NobodyOnline:
    """No socket is open in these tests."""

    async def online(
        self, org_id: uuid.UUID, other_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, bool]:
        del org_id
        return {other: False for other in other_ids}


@dataclass(frozen=True, slots=True)
class Messaging:
    homes: DatabaseAccess
    ports: PortDirectory
    accounts: Accounts
    profiles: Profiles
    conversations: Conversations
    messages: Messages
    releases: MessageAttachmentReleases
    held: Held
    topics: Topics

    async def conversation(
        self, store: uuid.UUID, supplier: uuid.UUID, user: uuid.UUID
    ) -> uuid.UUID:
        conversation_id = uuid.uuid4()
        async with self.homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
            session.add(
                Conversation(
                    id=conversation_id,
                    store_org_id=store,
                    supplier_org_id=supplier,
                    store_name=self.accounts.known[store].name,
                    supplier_name=self.accounts.known[supplier].name,
                )
            )
        return conversation_id


@pytest_asyncio.fixture
async def messaging(homes: DatabaseAccess) -> Messaging:
    """The slice over the test's database, with fake account and profile readers."""
    ports = PortDirectory()
    accounts, profiles = Accounts(), Profiles()
    held = Held()
    ports.install(
        [
            ACCOUNT_READER.bind(cast("AccountReader", accounts)),
            ACCOUNT_AVATAR_URLS.bind(cast("AccountAvatarReader", accounts)),
            PUBLIC_ACCOUNT_READER.bind(cast("PublicAccountReader", accounts)),
            PUBLIC_ACCOUNTS.bind(cast("PublicAccountsReader", accounts)),
            ACCOUNT_PROFILE_READER.bind(cast("AccountProfileReader", profiles)),
            AVATAR_URLS.bind(cast("AvatarUrlReader", profiles)),
            HELD_OBJECTS.bind(cast("HeldObjects", held)),
            AUTHENTICATOR.bind(BearerOfTheTest()),
        ]
    )
    outbox = EventOutbox(EventTypes(MESSAGING_EVENTS))
    presence = cast("PresenceReader", NobodyOnline())
    topics = Topics()
    releases = MessageAttachmentReleases(homes.transactions, ports)
    return Messaging(
        homes,
        ports,
        accounts,
        profiles,
        Conversations(homes.transactions, ports, outbox, presence, cast("MessageTopics", topics)),
        Messages(
            homes.transactions,
            ports,
            outbox,
            releases,
            cast("MessageTopics", topics),
        ),
        releases,
        held,
        topics,
    )
