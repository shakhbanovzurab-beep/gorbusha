"""Storage for benches whose code never reaches the bucket: every call fails."""

from collections.abc import AsyncIterator, Sequence
from contextlib import AbstractAsyncContextManager
from typing import Final, NoReturn

from gorbusha.core.storage.port import (
    Disposition,
    MultipartUpload,
    MultipartUploads,
    ObjectInfo,
    ObjectStorage,
    ObjectStream,
    PresignedRequest,
    UploadedPart,
)


def _unreached(operation: str) -> NoReturn:
    message = f"бакет в этом тесте не нужен, но вызван: {operation}"
    raise AssertionError(message)


class UnusedObjects:
    """Stands in for the bucket where the path under test must never touch it."""

    async def put(self, key: str, body: bytes, *, content_type: str) -> ObjectInfo:
        """Never reached."""
        _unreached("put")

    def open(self, key: str) -> AbstractAsyncContextManager[ObjectStream]:
        """Never reached."""
        _unreached("open")

    async def head(self, key: str) -> ObjectInfo | None:
        """Never reached."""
        _unreached("head")

    async def copy(self, source: str, target: str) -> None:
        """Never reached."""
        _unreached("copy")

    async def delete(self, key: str) -> None:
        """Never reached."""
        _unreached("delete")

    async def delete_many(self, keys: Sequence[str]) -> None:
        """Never reached."""
        _unreached("delete_many")

    def list_objects(self, prefix: str) -> AsyncIterator[ObjectInfo]:
        """Never reached."""
        _unreached("list_objects")

    async def presign_get(
        self,
        key: str,
        *,
        filename: str,
        disposition: Disposition,
        content_type: str | None = None,
    ) -> PresignedRequest:
        """Never reached."""
        _unreached("presign_get")

    async def presign_put(
        self, key: str, *, content_type: str, content_length: int
    ) -> PresignedRequest:
        """Never reached."""
        _unreached("presign_put")

    async def ping(self) -> None:
        """Never reached."""
        _unreached("ping")


class UnusedUploads:
    """Stands in for multipart uploads where the path under test must never start one."""

    async def create(self, key: str, *, content_type: str) -> MultipartUpload:
        """Never reached."""
        _unreached("create")

    async def presign_part(
        self, upload: MultipartUpload, number: int, *, content_length: int
    ) -> PresignedRequest:
        """Never reached."""
        _unreached("presign_part")

    async def upload_part(self, upload: MultipartUpload, number: int, body: bytes) -> UploadedPart:
        """Never reached."""
        _unreached("upload_part")

    async def list_parts(self, upload: MultipartUpload) -> list[UploadedPart]:
        """Never reached."""
        _unreached("list_parts")

    async def complete(self, upload: MultipartUpload, parts: Sequence[UploadedPart]) -> None:
        """Never reached."""
        _unreached("complete")

    async def abort(self, upload: MultipartUpload) -> None:
        """Never reached."""
        _unreached("abort")


UNUSED_OBJECTS: Final[ObjectStorage] = UnusedObjects()
UNUSED_UPLOADS: Final[MultipartUploads] = UnusedUploads()
