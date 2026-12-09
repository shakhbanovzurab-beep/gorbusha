"""The owner's share links and the public card behind them."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.application.shares import Shares
from gorbusha.features.identity.contracts import Principal, bearer_principal


class ShareBody(BaseModel):
    """An optional password; an empty value means a public link."""

    password: str | None = Field(default=None, max_length=128)


class FileShareLinkOut(BaseModel):
    """The link the owner copies."""

    url: str
    short_url: str | None
    password_required: bool


class PublicFileShareOut(BaseModel):
    """What a visitor may know before opening the bytes."""

    name: str
    content_type: str
    size_bytes: int
    password_required: bool


class ShareDownloadBody(BaseModel):
    """The password of a protected share, when it has one."""

    password: str | None = Field(default=None, max_length=128)


class FileShareDownloadOut(BaseModel):
    """A short-lived link to the shared bytes."""

    url: str
    expires_at: datetime


def build_shares_router(shares: Shares, ports: PortDirectory) -> APIRouter:
    """Share creation for the owner and the two public reads."""
    router = APIRouter(prefix="/v1/files", tags=["files"])
    signed_in = bearer_principal(ports)

    @router.post("/{file_id}/share", status_code=201)
    async def share_file(
        principal: Annotated[Principal, Depends(signed_in)],
        file_id: UUID,
        body: ShareBody | None = None,
    ) -> FileShareLinkOut:
        """Make a public link for one of the person's files."""
        link = await shares.create(principal, file_id, body.password if body else None)
        return FileShareLinkOut(
            url=link.url, short_url=link.short_url, password_required=link.password_required
        )

    @router.get("/share/{home}/{token}")
    async def public_share(
        home: Home, token: Annotated[str, Path(min_length=20, max_length=128)]
    ) -> PublicFileShareOut:
        """The card a visitor sees before opening a shared file."""
        found = await shares.public(home, token)
        return PublicFileShareOut(
            name=found.name,
            content_type=found.content_type,
            size_bytes=found.size_bytes,
            password_required=found.password_required,
        )

    @router.post("/share/{home}/{token}/download")
    async def download_shared(
        home: Home,
        token: Annotated[str, Path(min_length=20, max_length=128)],
        body: ShareDownloadBody | None = None,
    ) -> FileShareDownloadOut:
        """Open a protected share and return its signed download link."""
        link = await shares.download(home, token, body.password if body else None)
        return FileShareDownloadOut(url=link.url, expires_at=link.expires_at)

    return router
