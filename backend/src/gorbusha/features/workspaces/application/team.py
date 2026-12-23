"""The current account and its team (G0.5).

The frontend names its panel by the portal role; `X-Portal-Role` lets a person with both
a supplier and a store account choose the one the screen works in. Without it the primary
account is used, supplier first. Reads show the account and its active members; writes
require the `team` permission and go through the existing membership rules.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.access.accounts import JobTitle, Permission
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfile, Principal
from gorbusha.features.workspaces.application.account_profiles import (
    AccountEdit,
    EditRule,
    StoreProfilePatch,
    SupplierProfilePatch,
    read_tool_modules,
    rename_account,
    save_min_order,
    save_store_profile,
    save_supplier_profile,
    save_tool_modules,
)
from gorbusha.features.workspaces.application.members import Members
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    AccountFacts,
    AccountKind,
    AccountMembership,
    choose_account,
)
from gorbusha.features.workspaces.contracts.tools import ACCOUNT_TOOLS
from gorbusha.features.workspaces.domain.accounts import POSITION_ACCESS, permissions_of
from gorbusha.features.workspaces.domain.memberships import MembershipState
from gorbusha.features.workspaces.domain.tools import changed_tool_modules, normalize_tool_modules
from gorbusha.features.workspaces.infrastructure.organization_records import Membership


@dataclass(frozen=True, slots=True)
class MemberFacts:
    """One active member of the account as the team screen shows them."""

    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str | None
    job_title: JobTitle
    permissions: frozenset[Permission]
    is_owner: bool
    is_you: bool


@dataclass(frozen=True, slots=True)
class TeamFacts:
    """The account and its active team, with the position matrix."""

    account: AccountFacts
    members: tuple[MemberFacts, ...]
    positions: tuple[tuple[JobTitle, frozenset[Permission]], ...]


class Team:
    """Reads the current account and changes its team under the membership rules."""

    def __init__(self, transactions: Transactions, ports: PortDirectory, members: Members) -> None:
        self._transactions = transactions
        self._ports = ports
        self._members = members

    async def current(self, principal: Principal, role_hint: str | None) -> AccountMembership:
        """The active membership the screen works in; 403 without an account of that kind."""
        return choose_account(await self._memberships(principal), role_hint)

    async def require(
        self, principal: Principal, role_hint: str | None, permission: Permission
    ) -> AccountMembership:
        """The current membership, admitted only when its job title carries `permission`."""
        return choose_account(await self._memberships(principal), role_hint, permission)

    async def _memberships(self, principal: Principal) -> tuple[AccountMembership, ...]:
        async with self._transactions.begin(
            TenancyScope(principal.user_id), read_only=True
        ) as session:
            return await self._ports.get(ACCOUNT_READER).memberships(session, principal.user_id)

    async def tool_modules(self, principal: Principal, role_hint: str | None) -> dict[str, bool]:
        """The account's switched-off work tools, shared by every device of its members."""
        membership = await self.current(principal, role_hint)
        async with self._transactions.begin(
            TenancyScope(principal.user_id, membership.org_id), read_only=True
        ) as session:
            raw = await read_tool_modules(session, membership.org_id)
        return normalize_tool_modules(raw)

    async def set_tool_modules(
        self,
        principal: Principal,
        role_hint: str | None,
        modules: Mapping[str, bool],
    ) -> dict[str, bool]:
        """Store the account's tool map; a member with the cabinet right may change it.

        Slices whose state follows a switch change it in the same transaction, before the
        account's row: a switch is never on without the tool behind it.
        """
        membership = await self.require(principal, role_hint, Permission.CABINET)
        async with self._transactions.begin(
            TenancyScope(principal.user_id, membership.org_id)
        ) as session:
            stored = await read_tool_modules(session, membership.org_id)
            clean = changed_tool_modules(
                stored, modules, store=membership.kind is AccountKind.STORE
            )
            if membership.kind is AccountKind.STORE:
                for tools in self._ports.all(ACCOUNT_TOOLS):
                    await tools.tools_changed(session, membership.org_id, clean)
            await save_tool_modules(session, membership.org_id, clean)
        return clean

    async def read(self, principal: Principal, role_hint: str | None) -> TeamFacts:
        """The account and its active members."""
        membership = await self.current(principal, role_hint)
        accounts = self._ports.get(ACCOUNT_READER)
        profiles = self._ports.get(ACCOUNT_PROFILE_READER)
        async with self._transactions.begin(
            TenancyScope(principal.user_id, membership.org_id), read_only=True
        ) as session:
            account = await accounts.account(session, membership.org_id)
            if account is None:
                raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
            rows = (
                await session.execute(
                    select(
                        Membership.id,
                        Membership.user_id,
                        Membership.job_title,
                        Membership.permissions,
                        Membership.is_owner,
                    )
                    .where(
                        Membership.org_id == membership.org_id,
                        Membership.state == MembershipState.ACTIVE,
                    )
                    .order_by(
                        Membership.is_owner.desc(),
                        Membership.joined_at,
                        Membership.id,
                    )
                )
            ).all()
            items = []
            for row in rows:
                profile = await profiles.profile(session, row.user_id)
                items.append(
                    MemberFacts(
                        membership_id=row.id,
                        user_id=row.user_id,
                        full_name=_name(profile),
                        email=profile.email if profile is not None else None,
                        job_title=JobTitle(row.job_title),
                        permissions=permissions_of(
                            JobTitle(row.job_title),
                            is_owner=row.is_owner,
                            overrides=row.permissions,
                        ),
                        is_owner=row.is_owner,
                        is_you=row.user_id == principal.user_id,
                    )
                )
        return TeamFacts(
            account=account,
            members=tuple(items),
            positions=tuple((title, POSITION_ACCESS[title]) for title in JobTitle),
        )

    async def change_name(
        self, principal: Principal, role_hint: str | None, name: str
    ) -> AccountFacts:
        """The account's visible name; every member with the cabinet right may change it."""
        return await self._edit_account(
            principal,
            role_hint,
            EditRule(Permission.CABINET, None),
            lambda session, org_id: rename_account(session, org_id, name),
        )

    async def change_supplier_profile(
        self, principal: Principal, role_hint: str | None, patch: SupplierProfilePatch
    ) -> AccountFacts:
        """Save the supplier's contact person, phone and Telegram handle."""
        return await self._edit_account(
            principal,
            role_hint,
            EditRule(Permission.CABINET, AccountKind.SUPPLIER),
            lambda session, org_id: save_supplier_profile(session, org_id, patch),
        )

    async def change_store_profile(
        self, principal: Principal, role_hint: str | None, patch: StoreProfilePatch
    ) -> AccountFacts:
        """Save the store's public description, pavilion, contacts and Telegram handle."""
        return await self._edit_account(
            principal,
            role_hint,
            EditRule(Permission.CABINET, AccountKind.STORE),
            lambda session, org_id: save_store_profile(session, org_id, patch),
        )

    async def change_min_order(
        self, principal: Principal, role_hint: str | None, min_order: int
    ) -> AccountFacts:
        """The supplier's head sets the least order the store may place."""
        return await self._edit_account(
            principal,
            role_hint,
            EditRule(Permission.TEAM, AccountKind.SUPPLIER),
            lambda session, org_id: save_min_order(session, org_id, min_order),
        )

    async def _edit_account(
        self, principal: Principal, role_hint: str | None, rule: EditRule, change: AccountEdit
    ) -> AccountFacts:
        membership = await self.require(principal, role_hint, rule.permission)
        if rule.kind is not None and membership.kind is not rule.kind:
            # Коды ошибок прежние: account_not_supplier и account_not_store.
            raise AppError(f"account_not_{rule.kind.value}", HTTPStatus.UNPROCESSABLE_ENTITY)
        scope = TenancyScope(principal.user_id, membership.org_id)
        async with self._transactions.begin(scope) as session:
            await change(session, membership.org_id)
            await session.flush()
            account = await self._ports.get(ACCOUNT_READER).account(session, membership.org_id)
        if account is None:
            raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
        return account

    async def change_title(
        self,
        principal: Principal,
        role_hint: str | None,
        target_id: UUID,
        job_title: JobTitle,
        permissions: Collection[Permission] | None = None,
    ) -> None:
        """The head changes a member's job title and, optionally, their rights."""
        membership = await self.current(principal, role_hint)
        _require(membership, Permission.TEAM)
        await self._members.positions.change_job_title(
            TenancyScope(principal.user_id, membership.org_id),
            target_id,
            job_title,
            permissions,
        )

    async def remove(self, principal: Principal, role_hint: str | None, target_id: UUID) -> None:
        """The head removes a member; the owner and themselves stay."""
        membership = await self.current(principal, role_hint)
        _require(membership, Permission.TEAM)
        await self._members.remove(TenancyScope(principal.user_id, membership.org_id), target_id)

    async def transfer_ownership(
        self, principal: Principal, role_hint: str | None, target_id: UUID
    ) -> None:
        """The owner hands the account to an active member."""
        membership = await self.current(principal, role_hint)
        _require(membership, Permission.TEAM)
        if not membership.is_owner:
            raise AppError("forbidden", HTTPStatus.FORBIDDEN)
        await self._members.positions.transfer_ownership(
            TenancyScope(principal.user_id, membership.org_id), target_id
        )


def _require(membership: AccountMembership, permission: Permission) -> None:
    if permission not in membership.permissions:
        raise AppError("forbidden", HTTPStatus.FORBIDDEN)


def _name(profile: AccountProfile | None) -> str:
    return profile.display_name if profile is not None else "—"
