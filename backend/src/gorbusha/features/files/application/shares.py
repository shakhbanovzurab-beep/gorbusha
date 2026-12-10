"""Share links for one personal file, with an optional password.

The owner gets a link on the public cabinet and, when clck.ru answers, its short form. The
public side sees only the file's card until a correct password opens the bytes. The bytes
are always served through the edge's signed download path, never from a share token.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import cast
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.engine import RowMapping

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home, effective_home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.files.application.file_edits import file_gone
from gorbusha.features.files.domain.kinds import opens_inline
from gorbusha.features.files.domain.share import new_token, token_hash
from gorbusha.features.files.infrastructure.download_links import edge_link
from gorbusha.features.files.infrastructure.file_records import StorageFileRecord
from gorbusha.features.files.infrastructure.share_passwords import hash_password, password_matches
from gorbusha.features.files.infrastructure.share_records import FileShareRecord
from gorbusha.features.files.infrastructure.short_links import Shortener
from gorbusha.features.identity.contracts import Principal


@dataclass(frozen=True, slots=True)
class ShareLink:
    """What the owner copies: the full URL and, when available, its short form."""

    url: str
    short_url: str | None
    password_required: bool


@dataclass(frozen=True, slots=True)
class SharedFile:
    """The public card of a shared file, before its password is checked."""

    name: str
    content_type: str
    size_bytes: int
    password_required: bool


@dataclass(frozen=True, slots=True)
class SharedDownload:
    """A short-lived link to the shared bytes."""

    url: str
    expires_at: datetime


def share_gone() -> AppError:
    """No live share behind this token."""
    return AppError("share_not_found", HTTPStatus.NOT_FOUND)


def password_required() -> AppError:
    """The share has a password and the caller sent none."""
    return AppError("share_password_required", HTTPStatus.FORBIDDEN)


def password_invalid() -> AppError:
    """The share has a password and the caller's one is wrong."""
    return AppError("share_password_invalid", HTTPStatus.FORBIDDEN)


class Shares:
    """Creates and opens public share links."""

    def __init__(
        self,
        transactions: HomeTransactions,
        storage: tuple[Mapping[Home, ObjectStorage], str | None],
        base: str,
        shortener: Shortener,
    ) -> None:
        self._transactions = transactions
        self._objects, self._download_base = storage
        self._base = base.rstrip("/")
        self._shortener = shortener

    async def create(self, principal: Principal, file_id: UUID, password: str | None) -> ShareLink:
        """Make a fresh public token for one of the person's files."""
        cleaned = (password or "").strip()
        password_hash = await asyncio.to_thread(hash_password, cleaned) if cleaned else None
        token = new_token()
        digest = token_hash(token)
        async with self._transactions.begin(principal.scope()) as session:
            source = await session.scalar(
                select(StorageFileRecord)
                .where(
                    StorageFileRecord.id == file_id,
                    StorageFileRecord.user_id == principal.user_id,
                    StorageFileRecord.org_id.is_(None),
                    StorageFileRecord.deleted_at.is_(None),
                    StorageFileRecord.account_hidden.is_(False),
                )
                .with_for_update()
            )
            if source is None:
                raise file_gone()
            session.add(
                FileShareRecord(
                    id=new_id(),
                    user_id=principal.user_id,
                    file_id=source.id,
                    token_hash=digest,
                    password_hash=password_hash,
                )
            )
        url = f"{self._base}/app/share/{principal.home.value}/{token}"
        short = await self._shortener.shorten(url)
        return ShareLink(url=url, short_url=short, password_required=password_hash is not None)

    async def public(self, home: Home, token: str) -> SharedFile:
        """The card a visitor sees before opening the bytes."""
        row = await self._lookup(effective_home(home), token)
        return SharedFile(
            name=str(row["file_name"]),
            content_type=str(row["content_type"]),
            size_bytes=int(str(row["size_bytes"])),
            password_required=row["password_hash"] is not None,
        )

    async def download(self, home: Home, token: str, password: str | None) -> SharedDownload:
        """Check the password and make a signed download link for the edge."""
        home = effective_home(home)
        row = await self._lookup(home, token)
        stored = cast("str | None", row["password_hash"])
        if stored is not None:
            if not password:
                raise password_required()
            if not await asyncio.to_thread(password_matches, password, stored):
                raise password_invalid()
        object_key = str(row["object_key"])
        disposition = (
            Disposition.INLINE if opens_inline(str(row["content_type"])) else Disposition.ATTACHMENT
        )
        signed = await self._objects[home].presign_get(
            object_key,
            filename=str(row["file_name"]),
            disposition=disposition,
            content_type=str(row["content_type"]),
        )
        return SharedDownload(
            url=edge_link(signed.url, home, self._download_base),
            expires_at=signed.expires_at,
        )

    async def _lookup(self, home: Home, token: str) -> RowMapping:
        """The live share row through the security-definer function."""
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            row = (
                (
                    await session.execute(
                        text(
                            "SELECT file_name, content_type, size_bytes, password_hash, object_key "
                            "FROM files_public_share(:digest)"
                        ),
                        {"digest": token_hash(token)},
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            raise share_gone()
        return row
