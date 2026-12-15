"""Files of the person's File Manager attached by Leo's `mail.send` (they are already theirs)."""

from collections.abc import Sequence
from http import HTTPStatus
from typing import Final
from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts import FILE_READER, FileUnreadableError
from gorbusha.features.mail.domain.outgoing import OutgoingFile
from gorbusha.features.workspaces.contracts import Viewer

FILES_MAX_BYTES: Final = 20 * 1024 * 1024
FILES_MAX: Final = 20


async def manager_files(
    transactions: Transactions, ports: PortDirectory, scope: TenancyScope, file_ids: Sequence[UUID]
) -> list[OutgoingFile]:
    """The files' bytes, read through Files' access policy; at most 20 MiB in all."""
    if not file_ids:
        return []
    if len(file_ids) > FILES_MAX:
        raise AppError("attachments_limit", HTTPStatus.CONFLICT)
    readers = ports.all(FILE_READER)
    if not readers or scope.user_id is None:
        raise AppError("attachments_unavailable", HTTPStatus.CONFLICT)
    viewer = Viewer(scope.user_id, account_id=scope.org_id)
    async with transactions.begin(scope, read_only=True) as session:
        facts = await readers[0].facts(session, viewer, list(file_ids))
    found: list[OutgoingFile] = []
    total = 0
    for file_id in file_ids:
        fact = facts.get(file_id)
        if fact is None:
            raise AppError("file_not_found", HTTPStatus.NOT_FOUND)
        total += fact.size_bytes
        if total > FILES_MAX_BYTES:
            raise AppError("attachments_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        try:
            async with readers[0].open(viewer, file_id) as stream:
                content = b"".join([chunk async for chunk in stream.chunks(1024 * 1024)])
        except FileUnreadableError as error:
            raise AppError("file_not_found", HTTPStatus.NOT_FOUND) from error
        found.append(
            OutgoingFile(
                str(file_id),
                fact.name,
                fact.content_type or "application/octet-stream",
                content,
                inline=False,
            )
        )
    return found
