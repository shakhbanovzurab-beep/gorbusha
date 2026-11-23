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
    AccountFacts,
    AccountKind,
    AccountMembership,
    AccountReader,
    AccountStatus,
    Permission,
    PublicAccount,
    PublicAccountReader,
    Viewer,
)
from gorbusha.features.workspaces.domain.accounts import JobTitle
from tests.features.billing.people_bench import BearerOfTheTest
from tests.harness.database_access import DatabaseAccess


class Accounts:
    """The accounts a test names, as the workspace reader answers them."""

    def __init__(self) -> None:
        self.known: dict[uuid.UUID, AccountFacts] = {}
        self.by_user: dict[uuid.UUID, set[uuid.UUID]] = {}

    def add(self, name: str, kind: AccountKind, phone: str = "+7 000") -> uuid.UUID:
        org_id = uuid.uuid4()
        self.known[org_id] = AccountFacts(
            org_id=org_id,
            kind=kind,
            status=AccountStatus.ACTIVE,
            name=name,
            legal_name=name,
            city="Москва",
            address="",
            contact_name=name,
            phone=phone,
            email="",
            since=None,
            plan_id=None,
            supplier=None,
            store=None,
        )
        return org_id

    def join(self, user_id: uuid.UUID, org_id: uuid.UUID) -> None:
        """The person is the head of this account."""
        self.by_user.setdefault(user_id, set()).add(org_id)

    async def account(self, session: object, org_id: uuid.UUID) -> AccountFacts | None:
        del session
        return self.known.get(org_id)

    async def public_account(self, session: object, org_id: uuid.UUID) -> PublicAccount | None:
        del session
        facts = self.known.get(org_id)
        if facts is None:
            return None
        return PublicAccount(facts.org_id, facts.kind, facts.status, facts.name, facts.phone)

    async def memberships(
        self, session: object, user_id: uuid.UUID
    ) -> tuple[AccountMembership, ...]:
        del session
        return tuple(
            AccountMembership(
                org_id=org_id,
                membership_id=uuid.uuid4(),
                kind=self.known[org_id].kind,
                status=AccountStatus.ACTIVE,
                job_title=JobTitle.HEAD,
                is_owner=True,
                permissions=frozenset(Permission),
            )
            for org_id in sorted(self.by_user.get(user_id, set()))
        )


class Profiles:
    """Every person is addressed by the name the test gave them."""

    def __init__(self) -> None:
        self.names_by_id: dict[uuid.UUID, str] = {}

    async def names(self, session: object, user_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
        del session
        return {user_id: self.names_by_id.get(user_id, "Собеседник") for user_id in user_ids}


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
            PUBLIC_ACCOUNT_READER.bind(cast("PublicAccountReader", accounts)),
            ACCOUNT_PROFILE_READER.bind(cast("AccountProfileReader", profiles)),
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
