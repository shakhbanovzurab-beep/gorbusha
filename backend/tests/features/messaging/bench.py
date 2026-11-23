"""Messaging over the slot's database with the ports the routes read (G4.2)."""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from typing import cast

import pytest_asyncio

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfileReader
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.contracts.events import MESSAGING_EVENTS
from gorbusha.features.messaging.infrastructure.records import Conversation
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountFacts,
    AccountKind,
    AccountReader,
    AccountStatus,
)
from tests.harness.database_access import DatabaseAccess


class Accounts:
    """The accounts a test names, as the workspace reader answers them."""

    def __init__(self) -> None:
        self.known: dict[uuid.UUID, AccountFacts] = {}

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

    async def account(self, session: object, org_id: uuid.UUID) -> AccountFacts | None:
        del session
        return self.known.get(org_id)


class Profiles:
    """Every person is addressed by the name the test gave them."""

    def __init__(self) -> None:
        self.names_by_id: dict[uuid.UUID, str] = {}

    async def names(self, session: object, user_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
        del session
        return {user_id: self.names_by_id.get(user_id, "Собеседник") for user_id in user_ids}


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
    ports.install(
        [
            ACCOUNT_READER.bind(cast("AccountReader", accounts)),
            ACCOUNT_PROFILE_READER.bind(cast("AccountProfileReader", profiles)),
        ]
    )
    outbox = EventOutbox(EventTypes(MESSAGING_EVENTS))
    presence = cast("PresenceReader", NobodyOnline())
    return Messaging(
        homes,
        ports,
        accounts,
        profiles,
        Conversations(homes.transactions, ports, outbox, presence),
        Messages(homes.transactions, ports, outbox),
    )
