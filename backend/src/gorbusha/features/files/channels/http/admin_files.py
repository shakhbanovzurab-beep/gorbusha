"""Support's deleted files of a person (`/v1/admin/users/{user_id}/files*`, admin session; FL-D5).

The admin names the person and (both on the account's card): the list holds
the files deleted within the last 7 days, and a restore brings one back into the person's
File Manager and quota, shared nowhere. Both are audited; an account in its deletion
window answers 409 `account_deletion_scheduled` to both.
"""

from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.application.support_files import SupportFiles
from gorbusha.features.identity.contracts import require_admin


class HiddenFileOut(BaseModel):
    """A deleted file support may still restore."""

    id: UUID
    name: str
    size_bytes: int
    deleted_at: datetime


class HiddenFilesOut(BaseModel):
    """A person's deleted files, the latest deletion first."""

    files: list[HiddenFileOut]


def build_admin_files_router(support: SupportFiles, ports: PortDirectory) -> APIRouter:
    """Support's routes over deleted files."""
    router = APIRouter(
        prefix="/v1/admin/users", tags=["admin"], dependencies=[Depends(require_admin(ports))]
    )

    @router.get("/{user_id}/files")
    async def list_hidden_files(user_id: UUID) -> HiddenFilesOut:
        """The person's files deleted within the last 7 days."""
        found = await support.of_person(user_id)
        return HiddenFilesOut(
            files=[
                HiddenFileOut(
                    id=f.file_id, name=f.name, size_bytes=f.size_bytes, deleted_at=f.deleted_at
                )
                for f in found
            ]
        )

    @router.post("/{user_id}/files/{file_id}/restore", status_code=HTTPStatus.NO_CONTENT)
    async def restore_file(user_id: UUID, file_id: UUID) -> Response:
        """Bring a deleted file back into the person's File Manager and quota."""
        await support.restore(user_id, file_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    return router
