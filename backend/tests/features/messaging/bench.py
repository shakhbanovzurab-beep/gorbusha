"""Messaging over the slot's database with the ports the routes read (G4.2)."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest_asyncio
from cryptography.fernet import Fernet
from pydantic import SecretStr

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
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
    CONSENT_READER,
    AccountProfileReader,
    ConsentReader,
)
from gorbusha.features.identity.contracts.avatars import AVATAR_URLS, AvatarUrlReader
from gorbusha.features.messaging.application.attachment_releases import MessageAttachmentReleases
from gorbusha.features.messaging.application.conversation_models import Parties
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.application.receipts import Receipts
from gorbusha.features.messaging.contracts.call_alerts import CALL_ALERTS, CallAlert
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.infrastructure.records import Conversation
from gorbusha.features.messaging.infrastructure.sealing import BodySeal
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

    async def limit(self, user_id: uuid.UUID) -> int | None:
        del user_id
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

    async def discard(self, keys: Collection[str]) -> None:
        del keys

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

    async def prepare(self, held_ids: Collection[uuid.UUID]) -> None:
        self.prepared.extend(held_ids)


class Topics:
    """The frames a test's publishes carried, with the accounts they went to."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, object]] = []
        self.accounts: list[tuple[uuid.UUID, ...]] = []

    def _add(self, kind: str, parties: Parties, payload: object) -> None:
        self.frames.append((kind, payload))
        self.accounts.append(parties.accounts)

    async def message(self, parties: Parties, conversation_id: uuid.UUID, facts: object) -> None:
        self._add("message", parties, (conversation_id, facts))

    async def updated(
        self, readers: Collection[uuid.UUID], conversation_id: uuid.UUID, facts: object
    ) -> None:
        self.frames.append(("updated", (conversation_id, facts)))
        self.accounts.append(tuple(readers))

    async def deleted(
        self,
        accounts: Collection[uuid.UUID],
        conversation_id: uuid.UUID,
        ids: object,
        revision: int,
    ) -> None:
        self.frames.append(("deleted", (conversation_id, ids, revision)))
        self.accounts.append(tuple(accounts))

    async def pinned(self, parties: Parties, conversation_id: uuid.UUID, ids: object) -> None:
        self._add("pinned", parties, (conversation_id, ids))

    async def read(
        self,
        parties: Parties,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        org_id: uuid.UUID,
        seq: int,
    ) -> None:
        self._add("read", parties, (conversation_id, user_id, org_id, seq))

    async def delivered(
        self, parties: Parties, conversation_id: uuid.UUID, org_id: uuid.UUID, seq: int
    ) -> None:
        self._add("delivered", parties, (conversation_id, org_id, seq))

    async def changed(self, accounts: Collection[uuid.UUID], conversation_id: uuid.UUID) -> None:
        self.frames.append(("changed", (tuple(accounts), conversation_id)))

    async def call(self, parties: Parties, frame: dict[str, object]) -> None:
        self._add("call", parties, frame)

    async def typing(
        self, parties: Parties, conversation_id: uuid.UUID, user_id: uuid.UUID, org_id: uuid.UUID
    ) -> None:
        self._add("typing", parties, (conversation_id, user_id, org_id))

    async def presence(self, counterparts: object, org_id: uuid.UUID, *, online: bool) -> None:
        self.frames.append(("presence", (counterparts, org_id, online)))


class Alerts:
    """The call alerts messaging raised for devices with no cabinet open."""

    def __init__(self) -> None:
        self.raised: list[CallAlert] = []

    async def notify(self, alert: CallAlert) -> None:
        self.raised.append(alert)


def seal_with_test_key() -> BodySeal:
    """Sealing on, with a key made for the test: every test runs the at-rest path."""
    return BodySeal(FernetKeyRing(SecretStr(Fernet.generate_key().decode())), enabled=True)


class Consenting:
    """Every person consents to providers abroad: transcription may run (ADR 0099)."""

    async def cross_border(self, session: object, user_id: uuid.UUID) -> bool:
        del session, user_id
        return True


class NobodyOnline:
    """No socket is open in these tests."""

    async def online(
        self, org_id: uuid.UUID, other_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, bool]:
        del org_id
        return {other: False for other in other_ids}


@dataclass(frozen=True, slots=True)
class Messaging:
    db: DatabaseAccess
    ports: PortDirectory
    accounts: Accounts
    profiles: Profiles
    conversations: Conversations
    messages: Messages
    releases: MessageAttachmentReleases
    held: Held
    topics: Topics
    seal: BodySeal
    parts: MessagingParts
    receipts: Receipts
    alerts: Alerts

    async def conversation(
        self, store: uuid.UUID, supplier: uuid.UUID, user: uuid.UUID
    ) -> uuid.UUID:
        conversation_id = uuid.uuid4()
        async with self.db.transactions.begin(TenancyScope(user, store)) as session:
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
async def messaging(db: DatabaseAccess) -> Messaging:
    """The slice over the test's database, with fake account and profile readers."""
    ports = PortDirectory()
    accounts, profiles = Accounts(), Profiles()
    held, alerts = Held(), Alerts()
    ports.install(
        [
            ACCOUNT_READER.bind(cast("AccountReader", accounts)),
            ACCOUNT_AVATAR_URLS.bind(cast("AccountAvatarReader", accounts)),
            PUBLIC_ACCOUNT_READER.bind(cast("PublicAccountReader", accounts)),
            PUBLIC_ACCOUNTS.bind(cast("PublicAccountsReader", accounts)),
            ACCOUNT_PROFILE_READER.bind(cast("AccountProfileReader", profiles)),
            AVATAR_URLS.bind(cast("AvatarUrlReader", profiles)),
            CALL_ALERTS.bind(alerts),
            HELD_OBJECTS.bind(cast("HeldObjects", held)),
            AUTHENTICATOR.bind(BearerOfTheTest()),
            CONSENT_READER.bind(cast("ConsentReader", Consenting())),
        ]
    )
    outbox = EventOutbox(EventTypes(MESSAGING_EVENTS))
    presence = cast("PresenceReader", NobodyOnline())
    topics = Topics()
    releases = MessageAttachmentReleases(db.transactions, ports)
    seal = seal_with_test_key()
    parts = MessagingParts(db.transactions, ports, outbox, cast("MessageTopics", topics), seal)
    return Messaging(
        db,
        ports,
        accounts,
        profiles,
        Conversations(parts, presence),
        Messages(parts, releases),
        releases,
        held,
        topics,
        seal,
        parts,
        Receipts(parts),
        alerts,
    )
