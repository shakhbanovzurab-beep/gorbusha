"""The owner's share links and the public card behind them."""

from datetime import datetime, timedelta
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from starlette.requests import Request

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import client_address, rate_limited
from gorbusha.features.files.application.shares import Shares
from gorbusha.features.identity.contracts import Principal, bearer_principal

SHARE_DOWNLOAD_LIMIT: Final = RateLimit("files.share_download", 10, timedelta(minutes=1), 10)


def share_subject(request: Request) -> str:
    """Per address and share token: a brute force on one link stays in one bucket."""
    # nosemgrep: directly-returned-format-string — это ключ корзины лимита, а не ответ клиенту
    return f"{client_address(request)}:{request.path_params.get('token', '')}"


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


def build_shares_router(
    shares: Shares, ports: PortDirectory, limiter: RateLimiter | None = None
) -> APIRouter:
    """Share creation for the owner and the two public reads."""
    router = APIRouter(prefix="/v1/files", tags=["files"])
    signed_in = bearer_principal(ports)
    download_dependencies = (
        [Depends(rate_limited(limiter, SHARE_DOWNLOAD_LIMIT, share_subject))]
        if limiter is not None
        else []
    )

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

    @router.get("/share/{token}")
    async def public_share(
        token: Annotated[str, Path(min_length=20, max_length=128)],
    ) -> PublicFileShareOut:
        """The card a visitor sees before opening a shared file."""
        found = await shares.public(token)
        return PublicFileShareOut(
            name=found.name,
            content_type=found.content_type,
            size_bytes=found.size_bytes,
            password_required=found.password_required,
        )

    @router.post("/share/{token}/download", dependencies=download_dependencies)
    async def download_shared(
        token: Annotated[str, Path(min_length=20, max_length=128)],
        body: ShareDownloadBody | None = None,
    ) -> FileShareDownloadOut:
        """Open a protected share and return its signed download link."""
        link = await shares.download(token, body.password if body else None)
        return FileShareDownloadOut(url=link.url, expires_at=link.expires_at)

    return router
