"""Batch reads of public accounts and their owners (G0.2)."""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.workspaces.contracts import PublicAccount
from gorbusha.features.workspaces.domain.accounts import AccountKind, AccountStatus


async def public_account_by_id(session: AsyncSession, org_id: UUID) -> PublicAccount | None:
    """One account's public fields across tenants; RLS does not hide it here."""
    row = (
        (
            await session.execute(
                text(
                    "SELECT account_id, kind, status, name, phone "
                    "FROM workspaces_public_account(:org_id)"
                ),
                {"org_id": org_id},
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return PublicAccount(
        org_id=UUID(str(row["account_id"])),
        kind=AccountKind(str(row["kind"])),
        status=AccountStatus(str(row["status"])),
        name=str(row["name"]),
        phone=str(row["phone"]),
    )


async def public_accounts_by_id(
    session: AsyncSession, org_ids: Collection[UUID]
) -> Mapping[UUID, PublicAccount]:
    """The public fields of these accounts in one read; missing accounts are absent."""
    wanted = tuple(dict.fromkeys(org_ids))
    if not wanted:
        return {}
    rows = (
        (
            await session.execute(
                text(
                    "SELECT a.account_id, a.kind, a.status, a.name, a.phone "
                    "FROM unnest(CAST(:ids AS uuid[])) AS wanted(id) "
                    "CROSS JOIN LATERAL workspaces_public_account(wanted.id) AS a"
                ),
                {"ids": list(wanted)},
            )
        )
        .mappings()
        .all()
    )
    return {
        UUID(str(row["account_id"])): PublicAccount(
            org_id=UUID(str(row["account_id"])),
            kind=AccountKind(str(row["kind"])),
            status=AccountStatus(str(row["status"])),
            name=str(row["name"]),
            phone=str(row["phone"]),
        )
        for row in rows
    }


async def owners_by_org(session: AsyncSession, org_ids: Collection[UUID]) -> Mapping[UUID, UUID]:
    """The owner person of each account, in one read; an ownerless account is absent."""
    wanted = tuple(dict.fromkeys(org_ids))
    if not wanted:
        return {}
    rows = await session.execute(
        text("SELECT org_id, user_id FROM workspaces_public_owners(CAST(:ids AS uuid[]))"),
        {"ids": list(wanted)},
    )
    return {UUID(str(org_id)): UUID(str(user_id)) for org_id, user_id in rows}
