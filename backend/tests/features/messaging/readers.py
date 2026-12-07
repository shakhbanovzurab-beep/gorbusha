"""The account and profile readers messaging tests use (G4.2)."""

import uuid
from collections.abc import Collection
from dataclasses import replace

from gorbusha.core.kernel.homes import Home
from gorbusha.features.workspaces.contracts import (
    AccountFacts,
    AccountKind,
    AccountMembership,
    AccountStatus,
    Permission,
    PublicAccount,
)
from gorbusha.features.workspaces.domain.accounts import JobTitle


class Accounts:
    """The accounts a test names, as the workspace reader answers them."""

    def __init__(self) -> None:
        self.known: dict[uuid.UUID, AccountFacts] = {}
        self.by_user: dict[uuid.UUID, set[uuid.UUID]] = {}
        self.owner_of: dict[uuid.UUID, uuid.UUID] = {}
        self.avatars: dict[uuid.UUID, str] = {}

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
        self.owner_of[org_id] = user_id

    def rename(self, org_id: uuid.UUID, name: str) -> None:
        """The account's live name, after the conversation stored an older one."""
        self.known[org_id] = replace(self.known[org_id], name=name, legal_name=name)

    async def account(self, session: object, org_id: uuid.UUID) -> AccountFacts | None:
        del session
        return self.known.get(org_id)

    async def public_account(self, session: object, org_id: uuid.UUID) -> PublicAccount | None:
        del session
        facts = self.known.get(org_id)
        if facts is None:
            return None
        return PublicAccount(facts.org_id, facts.kind, facts.status, facts.name, facts.phone)

    async def public_accounts(
        self, session: object, org_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, PublicAccount]:
        del session
        found = {}
        for org_id in org_ids:
            facts = self.known.get(org_id)
            if facts is not None:
                found[org_id] = PublicAccount(
                    facts.org_id, facts.kind, facts.status, facts.name, facts.phone
                )
        return found

    async def owners(
        self, session: object, org_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, uuid.UUID]:
        del session
        return {org_id: self.owner_of[org_id] for org_id in org_ids if org_id in self.owner_of}

    async def urls(self, home: Home, org_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str | None]:
        del home
        return {org_id: self.avatars.get(org_id) for org_id in org_ids}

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
        self.avatars: dict[uuid.UUID, str] = {}

    async def names(self, session: object, user_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
        del session
        return {user_id: self.names_by_id.get(user_id, "Собеседник") for user_id in user_ids}

    async def avatar_urls(
        self, home: Home, user_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, str | None]:
        del home
        return {user_id: self.avatars.get(user_id) for user_id in user_ids}

    async def profile(self, session: object, user_id: uuid.UUID) -> None:
        del session, user_id
