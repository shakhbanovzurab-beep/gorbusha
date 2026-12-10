"""Edits of an account's own card: its name, contacts, store profile and minimum order.

Each edit runs inside the caller's transaction on the locked organization row; `Team`
checks the member's right and the account kind before calling it.
"""

import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.workspaces.domain.accounts import AccountKind, Permission
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Organization,
    StoreProfile,
    SupplierProfile,
)

TELEGRAM = re.compile(r"^[A-Za-z0-9_]{5,32}$")
# Правка внутри транзакции: сессия и id организации, чью строку она меняет.
AccountEdit = Callable[[AsyncSession, UUID], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class EditRule:
    """Who may make an account edit: the member's right and, if any, the account kind."""

    permission: Permission
    kind: AccountKind | None = None


@dataclass(frozen=True, slots=True)
class SupplierProfilePatch:
    """The supplier card contacts: person, phone and Telegram."""

    contact_name: str
    phone: str
    telegram_username: str


@dataclass(frozen=True, slots=True)
class StoreProfilePatch:
    """The store card a supplier sees: description, pavilion and contacts."""

    profile: str
    address: str
    contact_name: str
    phone: str
    telegram_username: str


async def rename_account(session: AsyncSession, org_id: UUID, name: str) -> None:
    """Set the account's visible name; a blank name is refused (422)."""
    clean = name.strip()
    if not clean:
        raise AppError("account_name_blank", HTTPStatus.UNPROCESSABLE_ENTITY)
    organization = await _locked_organization(session, org_id)
    organization.name = clean


async def save_supplier_profile(
    session: AsyncSession, org_id: UUID, patch: SupplierProfilePatch
) -> None:
    """Save the supplier's contact person, phone and Telegram handle."""
    telegram = telegram_handle(patch.telegram_username)
    organization = await _locked_organization(session, org_id)
    organization.contact_name = patch.contact_name.strip()[:120]
    organization.phone = patch.phone.strip()[:40]
    supplier = await session.get(SupplierProfile, org_id, with_for_update=True)
    if supplier is None:
        supplier = SupplierProfile(org_id=org_id)
        session.add(supplier)
    supplier.telegram_username = telegram


async def save_store_profile(session: AsyncSession, org_id: UUID, patch: StoreProfilePatch) -> None:
    """Save the store's public description, pavilion, contacts and Telegram handle."""
    telegram = telegram_handle(patch.telegram_username)
    organization = await _locked_organization(session, org_id)
    organization.address = patch.address.strip()[:300]
    organization.contact_name = patch.contact_name.strip()[:120]
    organization.phone = patch.phone.strip()[:40]
    store = await session.get(StoreProfile, org_id, with_for_update=True)
    if store is None:
        store = StoreProfile(org_id=org_id, profile="", telegram_username="")
        session.add(store)
    store.profile = patch.profile.strip()[:300]
    store.telegram_username = telegram


async def save_min_order(session: AsyncSession, org_id: UUID, min_order: int) -> None:
    """Set the least order a store may place with the supplier; never below zero."""
    profile = await session.get(SupplierProfile, org_id, with_for_update=True)
    if profile is None:
        # A supplier made before the profile row existed gets it on the first save.
        profile = SupplierProfile(org_id=org_id, min_order=max(0, min_order))
        session.add(profile)
    else:
        profile.min_order = max(0, min_order)


async def read_tool_modules(session: AsyncSession, org_id: UUID) -> Mapping[str, object] | None:
    """The raw tool map stored on the account, before normalising."""
    return await session.scalar(select(Organization.tool_modules).where(Organization.id == org_id))


async def save_tool_modules(
    session: AsyncSession, org_id: UUID, modules: Mapping[str, bool]
) -> None:
    """Store the account's already normalised tool map."""
    await session.execute(
        update(Organization).where(Organization.id == org_id).values(tool_modules=dict(modules))
    )


def telegram_handle(value: str) -> str:
    """The bare Telegram username from a handle or a t.me link; an invalid one is refused."""
    text = value.strip()
    for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
        if text.casefold().startswith(prefix):
            text = text[len(prefix) :]
            break
    text = text.removeprefix("@").rstrip("/")
    if text and TELEGRAM.fullmatch(text) is None:
        raise AppError("store_telegram_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


async def _locked_organization(session: AsyncSession, org_id: UUID) -> Organization:
    organization = await session.get(Organization, org_id, with_for_update=True)
    if organization is None:
        raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
    return organization
