"""Accounts and memberships as the account API and the portal read them (G0.2).

The query joins the profile of the account's kind, so a supplier and a store return the
same `AccountFacts` shape with one of the two profiles filled. Permissions are derived
from the job title; nothing here is cached.
"""

from collections.abc import Collection, Mapping
from typing import cast
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.workspaces.contracts import (
    AccountBrief,
    AccountFacts,
    AccountMember,
    AccountMembership,
    AccountReader,
    PublicAccount,
    PublicStore,
    StoreFacts,
    SupplierFacts,
)
from gorbusha.features.workspaces.domain.accounts import (
    AccountKind,
    AccountStatus,
    DirectoryStatus,
    JobTitle,
    permissions_of,
)
from gorbusha.features.workspaces.domain.memberships import MembershipState
from gorbusha.features.workspaces.infrastructure.account_batches import (
    owners_by_org,
    public_account_by_id,
    public_accounts_by_id,
)
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
    SupplierProfile,
)

# The order the portal and the admin projection choose a primary account in.
KIND_PRIORITY = (AccountKind.SUPPLIER, AccountKind.STORE)


class AccountDirectory(AccountReader):
    """Reads accounts and a person's memberships in the transaction's home."""

    async def public_account(self, session: AsyncSession, org_id: UUID) -> PublicAccount | None:
        """One account's public fields, across tenants; RLS does not hide it here."""
        return await public_account_by_id(session, org_id)

    async def public_accounts(
        self, session: AsyncSession, org_ids: Collection[UUID]
    ) -> Mapping[UUID, PublicAccount]:
        """The public fields of these accounts in one read; missing accounts are absent."""
        return await public_accounts_by_id(session, org_ids)

    async def owners(self, session: AsyncSession, org_ids: Collection[UUID]) -> Mapping[UUID, UUID]:
        """The owner person of each account, in one read; an ownerless account is absent."""
        return await owners_by_org(session, org_ids)

    async def public_stores(self, session: AsyncSession) -> tuple[PublicStore, ...]:
        """The public fields of every active store of the transaction's home."""
        rows = (
            (
                await session.execute(
                    text(
                        "SELECT account_id, status, name, city, phone, profile, address, "
                        "contact_name, telegram_username, registered_at "
                        "FROM workspaces_public_stores()"
                    )
                )
            )
            .mappings()
            .all()
        )
        return tuple(
            PublicStore(
                org_id=UUID(str(row["account_id"])),
                status=AccountStatus(str(row["status"])),
                name=str(row["name"]),
                city=str(row["city"]),
                phone=str(row["phone"]),
                profile=str(row["profile"]),
                address=str(row["address"]),
                contact_name=str(row["contact_name"]),
                telegram_username=str(row["telegram_username"]),
                registered_at=row["registered_at"],
            )
            for row in rows
        )

    async def memberships(
        self, session: AsyncSession, user_id: UUID
    ) -> tuple[AccountMembership, ...]:
        """The person's active memberships, oldest first, with kind and permissions."""
        rows = await session.execute(
            select(
                Membership.org_id,
                Membership.id,
                Membership.job_title,
                Membership.permissions,
                Membership.is_owner,
                Organization.kind,
                Organization.status,
            )
            .join(Organization, Organization.id == Membership.org_id)
            .where(Membership.user_id == user_id, Membership.state == MembershipState.ACTIVE)
            .order_by(Membership.joined_at)
        )
        return tuple(
            AccountMembership(
                org_id=org_id,
                membership_id=membership_id,
                kind=AccountKind(kind),
                status=AccountStatus(status),
                job_title=JobTitle(title),
                is_owner=is_owner,
                permissions=permissions_of(JobTitle(title), is_owner=is_owner, overrides=overrides),
            )
            for org_id, membership_id, title, overrides, is_owner, kind, status in rows
        )

    async def accounts_of(
        self, session: AsyncSession, user_ids: Collection[UUID]
    ) -> Mapping[UUID, tuple[AccountBrief, ...]]:
        """The active memberships of these people with their account fields."""
        if not user_ids:
            return {}
        rows = await session.execute(
            select(
                Membership.user_id,
                Membership.org_id,
                Membership.job_title,
                Membership.permissions,
                Membership.is_owner,
                Organization.kind,
                Organization.status,
                Organization.name,
                Organization.legal_name,
                Organization.city,
                SupplierProfile.specialization,
                SupplierProfile.description,
                StoreProfile.profile,
            )
            .join(Organization, Organization.id == Membership.org_id)
            .outerjoin(SupplierProfile, SupplierProfile.org_id == Membership.org_id)
            .outerjoin(StoreProfile, StoreProfile.org_id == Membership.org_id)
            .where(
                Membership.user_id.in_(list(user_ids)),
                Membership.state == MembershipState.ACTIVE,
            )
            .order_by(Membership.joined_at)
        )
        found: dict[UUID, list[AccountBrief]] = {}
        for row in rows:
            kind = AccountKind(row.kind)
            title = JobTitle(row.job_title)
            found.setdefault(row.user_id, []).append(
                AccountBrief(
                    account_id=row.org_id,
                    kind=kind,
                    status=AccountStatus(row.status),
                    name=row.name,
                    legal_name=row.legal_name,
                    city=row.city,
                    detail=_detail(
                        kind,
                        row.specialization,
                        row.description,
                        row.profile,
                        row.legal_name,
                    ),
                    job_title=title,
                    is_owner=row.is_owner,
                    permissions=permissions_of(
                        title, is_owner=row.is_owner, overrides=row.permissions
                    ),
                )
            )
        return {user_id: tuple(items) for user_id, items in found.items()}

    async def account(self, session: AsyncSession, org_id: UUID) -> AccountFacts | None:
        """One account with its common fields and its kind profile."""
        row = (
            await session.execute(
                select(Organization, SupplierProfile, StoreProfile)
                .outerjoin(SupplierProfile, SupplierProfile.org_id == Organization.id)
                .outerjoin(StoreProfile, StoreProfile.org_id == Organization.id)
                .where(Organization.id == org_id)
            )
        ).one_or_none()
        if row is None:
            return None
        account, supplier, store = row
        return _account_facts(
            account, cast("SupplierProfile | None", supplier), cast("StoreProfile | None", store)
        )

    async def members(self, session: AsyncSession, org_id: UUID) -> tuple[AccountMember, ...]:
        """The active people of the account, oldest membership first."""
        rows = await session.execute(
            select(Membership.user_id, Membership.job_title, Membership.is_owner)
            .where(
                Membership.org_id == org_id,
                Membership.state == MembershipState.ACTIVE,
            )
            .order_by(Membership.joined_at, Membership.id)
        )
        return tuple(
            AccountMember(UUID(str(user_id)), JobTitle(str(title)), bool(owner))
            for user_id, title, owner in rows
        )

    async def members_for_operator(
        self, session: AsyncSession, org_id: UUID
    ) -> tuple[AccountMember, ...]:
        """The account's active people for a moderation decision, across tenants."""
        rows = await session.execute(
            text("SELECT user_id, job_title, is_owner FROM complaints_account_members(:org_id)"),
            {"org_id": org_id},
        )
        return tuple(
            AccountMember(UUID(str(user_id)), JobTitle(str(title)), bool(owner))
            for user_id, title, owner in rows
        )

    async def all_accounts(self, session: AsyncSession) -> tuple[AccountFacts, ...]:
        """Every account of the home with its kind profile, oldest first."""
        rows = await session.execute(
            select(Organization, SupplierProfile, StoreProfile)
            .outerjoin(SupplierProfile, SupplierProfile.org_id == Organization.id)
            .outerjoin(StoreProfile, StoreProfile.org_id == Organization.id)
            .order_by(Organization.created_at, Organization.id)
        )
        return tuple(
            _account_facts(
                account,
                cast("SupplierProfile | None", supplier),
                cast("StoreProfile | None", store),
            )
            for account, supplier, store in rows
        )


def _account_facts(
    account: Organization, supplier: SupplierProfile | None, store: StoreProfile | None
) -> AccountFacts:
    """The shared shape of one account with its kind profile."""
    return AccountFacts(
        org_id=account.id,
        kind=AccountKind(account.kind),
        status=AccountStatus(account.status),
        name=account.name,
        legal_name=account.legal_name,
        city=account.city,
        address=account.address,
        contact_name=account.contact_name,
        phone=account.phone,
        email=account.email,
        since=account.since,
        plan_id=account.plan_id,
        supplier=(
            SupplierFacts(
                specialization=supplier.specialization,
                description=supplier.description,
                rating=supplier.rating,
                delivery_days=supplier.delivery_days,
                min_order=supplier.min_order,
                tags=tuple(supplier.tags),
                directory_status=DirectoryStatus(supplier.directory_status),
            )
            if supplier is not None
            else None
        ),
        store=(
            StoreFacts(profile=store.profile, telegram_username=store.telegram_username)
            if store is not None
            else None
        ),
        created_at=account.created_at,
        slug=account.slug,
        avatar_key=account.avatar_key,
    )


def _detail(
    kind: AccountKind,
    specialization: str,
    description: str,
    profile: str,
    legal_name: str,
) -> str | None:
    """The one line under the company: a supplier's specialty, a store's profile, a legal name."""
    if kind is AccountKind.SUPPLIER:
        return specialization or description or legal_name or None
    return profile or legal_name or None
