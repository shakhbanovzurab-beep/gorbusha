"""The bucket side of a desktop recording upload: assembled size and part state."""

from http import HTTPStatus
from uuid import UUID

import structlog

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.storage.errors import ObjectNotFoundError, StorageUnavailableError
from gorbusha.core.storage.port import MultipartUpload, MultipartUploads, ObjectStorage
from gorbusha.features.notes.domain.recording_upload import NO_PARTS, NO_UPLOAD, UploadState

log = structlog.stdlib.get_logger(__name__)


async def assembled(
    uploads: MultipartUploads, objects: ObjectStorage, upload: MultipartUpload
) -> int:
    """The object's size once assembled; one assembled before its commit was lost counts."""
    try:
        parts = await uploads.list_parts(upload)
    except ObjectNotFoundError:
        parts = None
    if parts is not None:
        if not parts:
            raise AppError(NO_PARTS, HTTPStatus.CONFLICT)
        await uploads.complete(upload, parts)
    info = await objects.head(upload.key)
    if info is None:
        raise AppError(NO_UPLOAD, HTTPStatus.CONFLICT)
    return info.size


async def listed(
    uploads: MultipartUploads, run_id: UUID, upload: MultipartUpload
) -> UploadState | None:
    """The upload's state from the bucket's list of parts; None when the upload is gone."""
    try:
        parts = await uploads.list_parts(upload)
    except ObjectNotFoundError:
        return None
    return UploadState(
        run_id, upload.upload_id, received=tuple(part.number for part in parts),
        bytes_received=sum(part.size for part in parts),
    )  # fmt: skip


async def abort_quietly(uploads: MultipartUploads, upload: MultipartUpload) -> None:
    """Abort a dropped upload after commit; the bucket life cycle covers a failure."""
    try:
        await uploads.abort(upload)
    except ObjectNotFoundError:
        return
    except StorageUnavailableError:
        log.warning("Не удалось прервать загрузку записи", upload_id=upload.upload_id)
