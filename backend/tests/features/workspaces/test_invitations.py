"""Invitations: create, e-mail link, accept and revoke (G0.5c)."""

import uuid
from collections.abc import Collection, Mapping
from typing import cast

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.email.messages import OutgoingEmail
from gorbusha.core.email.port import EmailPort
from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AccountProfile,
    Principal,
)
from gorbusha.features.identity.infrastructure.records import User
from gorbusha.features.workspaces.application.invitations import (
    Invitations,
    InvitationWiring,
)
from gorbusha.features.workspaces.application.members import Members
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle, Permission
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

BUYER_EMAIL = "buyer@example.test"


class Profiles:
    def __init__(self) -> None:
        self.emails: dict[uuid.UUID, str] = {}

    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        del session
        return AccountProfile(
            display_name=f"User {user_id.hex[:6]}",
            language="en",
            timezone=None,
            email=self.emails.get(user_id, f"{user_id.hex[:6]}@example.test"),
        )

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        del session
        return {user_id: f"User {user_id.hex[:6]}" for user_id in user_ids}


class Outbox:
    async def add(self, session: AsyncSession, event: DomainEvent) -> None:
        del session, event


class Mail:
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []

    async def enqueue(self, session: AsyncSession, email: OutgoingEmail) -> uuid.UUID | None:
        del session
        self.sent.append(email)
        return uuid.uuid4()


def principal(user_id: uuid.UUID) -> Principal:
    return Principal(user_id=user_id, home=Home.RU, token_version=1)


def build(homes: DatabaseAccess) -> tuple[Invitations, Mail, Profiles]:
    profiles, mail = Profiles(), Mail()
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            ACCOUNT_PROFILE_READER.bind(profiles),
        ]
    )
    members = Members(homes.transactions, cast(EventOutbox, Outbox()), WorkspaceAuditLog())
    team = Team(homes.transactions, ports, members)
    invitations = Invitations(
        InvitationWiring(
            transactions=homes.transactions,
            team=team,
            ports=ports,
            outbox=cast(EventOutbox, Outbox()),
            audit=WorkspaceAuditLog(),
            email=cast(EmailPort, mail),
            base_url="https://app.example",
        )
    )
    return invitations, mail, profiles


async def seed(homes: DatabaseAccess, owner: uuid.UUID, buyer: uuid.UUID) -> uuid.UUID:
    org = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, buyer)) as session:
        session.add(
            User(
                id=buyer,
                email=BUYER_EMAIL,
                password_hash=None,
                full_name="Buyer",
                language="en",
            )
        )
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"invite-{org.hex[:8]}",
                name="Invite Co",
                kind=AccountKind.SUPPLIER.value,
                created_by=owner,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=owner,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
    return org


def token_of(mail: Mail) -> str:
    return mail.sent[0].secrets["link"].rsplit("/", 1)[-1]


async def test_an_invitation_is_mailed_and_accepted(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    org = await seed(homes, owner, buyer)
    invitations, mail, profiles = build(homes)
    profiles.emails.setdefault(buyer, BUYER_EMAIL)

    created = await invitations.create(principal(owner), None, BUYER_EMAIL, JobTitle.SALES)
    assert created.email == BUYER_EMAIL
    assert mail.sent[0].recipient == BUYER_EMAIL
    assert mail.sent[0].template == "accounts.invitation"

    accepted = await invitations.accept(principal(buyer), token_of(mail))
    assert (accepted.org_id, accepted.job_title) == (org, JobTitle.SALES)

    facts = await Team(homes.transactions, _ports(profiles), _members(homes)).read(
        principal(buyer), None
    )
    assert {item.user_id for item in facts.members} == {buyer, owner}
    assert await invitations.pending(principal(owner), None) == ()


async def test_a_wrong_address_cannot_accept(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    owner, buyer, stranger = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await seed(homes, owner, buyer)
    invitations, mail, profiles = build(homes)
    profiles.emails[buyer] = BUYER_EMAIL
    profiles.emails[stranger] = "stranger@example.test"
    await invitations.create(principal(owner), None, BUYER_EMAIL, JobTitle.SALES)

    with pytest.raises(AppError) as raised:
        await invitations.accept(principal(stranger), token_of(mail))
    assert raised.value.code == "invitation_not_found"


async def test_revoke_stops_the_link(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    await seed(homes, owner, buyer)
    invitations, mail, profiles = build(homes)
    profiles.emails[buyer] = BUYER_EMAIL
    created = await invitations.create(principal(owner), None, BUYER_EMAIL, JobTitle.SALES)

    await invitations.revoke(principal(owner), None, created.id)

    with pytest.raises(AppError) as raised:
        await invitations.accept(principal(buyer), token_of(mail))
    assert raised.value.code == "invitation_not_found"


async def test_a_blocked_account_accepts_no_new_member(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    org = await seed(homes, owner, buyer)
    invitations, mail, profiles = build(homes)
    profiles.emails[buyer] = BUYER_EMAIL
    await invitations.create(principal(owner), None, BUYER_EMAIL, JobTitle.SALES)
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, org)) as session:
        account = await session.get(Organization, org)
        assert account is not None
        account.status = "frozen"

    with pytest.raises(AppError) as raised:
        await invitations.accept(principal(buyer), token_of(mail))

    assert raised.value.code == "account_blocked"


def _ports(profiles: Profiles) -> PortDirectory:
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            ACCOUNT_PROFILE_READER.bind(profiles),
        ]
    )
    return ports


def _members(homes: DatabaseAccess) -> Members:
    return Members(homes.transactions, cast(EventOutbox, Outbox()), WorkspaceAuditLog())


async def test_the_account_holds_at_most_five_people(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    """The owner and four salespeople; a sixth invitation has no seat."""
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    org = await seed(homes, owner, buyer)
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, org)) as session:
        for _ in range(4):
            session.add(
                Membership(
                    id=uuid.uuid4(),
                    org_id=org,
                    user_id=uuid.uuid4(),
                    role="member",
                    job_title=JobTitle.SALES.value,
                )
            )
    invitations, mail, _ = build(homes)

    with pytest.raises(AppError) as raised:
        await invitations.create(principal(owner), None, "sixth@example.test", JobTitle.SALES)

    assert raised.value.code == "team_full"
    assert mail.sent == []


async def test_an_invitation_carries_the_rights_it_was_sent_with(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    org = await seed(homes, owner, buyer)
    invitations, mail, profiles = build(homes)
    profiles.emails[buyer] = BUYER_EMAIL
    await invitations.create(
        principal(owner), None, BUYER_EMAIL, JobTitle.SALES, [Permission.CABINET]
    )

    accepted = await invitations.accept(principal(buyer), token_of(mail))

    async with homes.transactions.begin(
        TenancyScope(Home.RU, buyer, org), read_only=True
    ) as session:
        permissions = await session.scalar(
            select(Membership.permissions).where(Membership.id == accepted.membership_id)
        )
    assert permissions == ["cabinet"]
