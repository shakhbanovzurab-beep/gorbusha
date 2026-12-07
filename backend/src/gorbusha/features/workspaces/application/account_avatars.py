"""The account's avatar: one image for the whole account, signed for the lists (G0.2)."""

import hashlib
from collections.abc import Collection, Mapping
from http import HTTPStatus
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.media.avatars import AvatarProblem, check_avatar
from gorbusha.core.storage.errors import StorageRejectedError, StorageUnavailableError
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.workspaces.infrastructure.organization_records import Organization

AVATAR_PREFIX = "account-avatars/"
STORAGE_FAILURES = (StorageUnavailableError, StorageRejectedError)
log = structlog.stdlib.get_logger(__name__)


class AccountAvatars:
    """Stores one avatar per account and signs its links for every cabinet page."""

    def __init__(
        self, transactions: HomeTransactions, objects: Mapping[Home, ObjectStorage]
    ) -> None:
        self._transactions = transactions
        self._objects = objects

    async def set(self, home: Home, org_id: UUID, user_id: UUID, data: bytes) -> str | None:
        """Store a checked image as the account's avatar and return its public link."""
        check = check_avatar(data)
        if check.format is None:
            problem = check.problem or AvatarProblem.NOT_AN_IMAGE
            status = (
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                if problem is AvatarProblem.TOO_LARGE
                else HTTPStatus.UNPROCESSABLE_ENTITY
            )
            raise AppError(problem.value, status)
        digest = hashlib.sha256(data).hexdigest()[:32]
        key = f"{AVATAR_PREFIX}{org_id}/{digest}.{check.format.extension}"
        await self._objects[home].put(key, data, content_type=check.format.value)
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
            previous = await _replace(session, org_id, key)
        await self._forget(home, previous, key)
        return await self.url(home, key)

    async def clear(self, home: Home, org_id: UUID, user_id: UUID) -> None:
        """Remove the account's avatar; the initials take its place."""
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
            previous = await _replace(session, org_id, None)
        await self._forget(home, previous, None)

    async def url(self, home: Home, key: str | None) -> str | None:
        """A 15-minute link to the account's avatar, or None."""
        if not key:
            return None
        extension = key.rsplit(".", 1)[-1]
        request = await self._objects[home].presign_get(
            key, filename=f"avatar.{extension}", disposition=Disposition.INLINE
        )
        return request.url

    async def urls(self, home: Home, org_ids: Collection[UUID]) -> Mapping[UUID, str | None]:
        """A link to each account's avatar, or None when it has none."""
        wanted = tuple(dict.fromkeys(org_ids))
        if not wanted:
            return {}
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            rows = await session.execute(
                text(
                    "SELECT org_id, avatar_key FROM workspaces_public_avatar_keys("
                    "CAST(:ids AS uuid[]))"
                ),
                {"ids": list(wanted)},
            )
            found = {UUID(str(org_id)): str(key) for org_id, key in rows}
        return {org_id: await self.url(home, found.get(org_id)) for org_id in wanted}

    async def _forget(self, home: Home, previous: str | None, current: str | None) -> None:
        if previous is None or previous == current:
            return
        try:
            await self._objects[home].delete(previous)
        except STORAGE_FAILURES:
            # An orphan in the bucket is harmless: erasing the account's prefix removes it.
            log.warning("Прежний аватар аккаунта не удалён", key=previous)


async def _replace(session: AsyncSession, org_id: UUID, key: str | None) -> str | None:
    organization = await session.get(Organization, org_id, with_for_update=True)
    if organization is None:
        raise AppError("account_not_found", HTTPStatus.NOT_FOUND)
    previous = organization.avatar_key
    organization.avatar_key = key
    return previous
