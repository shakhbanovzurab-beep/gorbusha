"""Leo's file-content write: a new text file or a replaced one (files step 9).

`plan` checks the target is the person's own text file, or that a new name and folder are
allowed, and freezes the exact text. `preview` words the card with the text as its body.
`execute` stores the bytes before the Action Gateway's transaction — no transaction spans a
storage call (§14 rule 8) — and, when the row cannot change, puts the old bytes back or
deletes the new object, so a failed approval leaves the File Manager as it was.
"""

from collections.abc import Awaitable, Callable
from contextlib import suppress
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.storage.errors import ObjectNotFoundError, StorageRejectedError
from gorbusha.features.files.application.file_content import (
    CONTENT_MAX,
    FileContent,
    content_type_of,
    text_bytes,
    writable,
)
from gorbusha.features.files.channels import agent_previews as words
from gorbusha.features.files.channels.agent_tool_writes import person, tool_error
from gorbusha.features.files.channels.agent_tools import WRITE
from gorbusha.features.files.channels.agent_write_models import TextFile, WriteText
from gorbusha.features.files.domain.kinds import plain_text
from gorbusha.features.files.domain.names import NameRuleError, checked_name
from gorbusha.features.identity.contracts import Principal

type Effect[O] = Callable[[AsyncSession], Awaitable[O]]
type Cleanup = Callable[[], Awaitable[None]]


class FileContentWrites:
    """Plans, previews and executes the person's text-file content write."""

    def __init__(
        self, transactions: Transactions, services: tuple[FileContent, ActionItems]
    ) -> None:
        self._transactions = transactions
        self._content, self._items = services

    def bound(self) -> tuple[WriteTool[WriteText, TextFile]]:
        """The content write tool: create by name or replace by id."""
        return (WriteTool(WRITE, self.plan, self.preview, self.execute),)

    async def plan(self, arguments: WriteText, context: ToolContext) -> PlannedEffect | ToolError:
        """Freeze either a new file's name, folder and text, or an existing file's new text."""
        if arguments.file_id is not None:
            return await self._plan_replace(arguments, context)
        return await self._plan_create(arguments, context)

    async def _plan_create(
        self, arguments: WriteText, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Freeze the new file's name, folder and text."""
        if arguments.name is None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
        try:
            name = checked_name(arguments.name)
        except NameRuleError:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
        if not writable(name):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
        body = text_bytes(arguments.content)
        if len(body) > CONTENT_MAX:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "content"})
        if (
            arguments.folder_id is not None
            and await self._folder(context, arguments.folder_id) is None
        ):
            return ToolError(ToolErrorCode.NOT_FOUND)
        file_id = new_id()
        folder = None if arguments.folder_id is None else str(arguments.folder_id)
        return PlannedEffect(
            (str(file_id),),
            {
                "file_id": str(file_id),
                "name": name,
                "folder_id": folder,
                "content": arguments.content,
                "size_bytes": len(body),
                "created": True,
            },
        )

    async def _plan_replace(
        self, arguments: WriteText, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Freeze the person's text file and its new text."""
        if arguments.file_id is None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "file_id"})
        principal = person(context)
        async with self._transactions.begin(context.scope, read_only=True) as session:
            record = await self._content.file(session, principal, arguments.file_id)
        if record is None:
            return ToolError(ToolErrorCode.NOT_FOUND)
        if not plain_text(record.name):
            return ToolError(ToolErrorCode.FAILED, {"reason": "not_text"})
        if record.size_bytes > CONTENT_MAX:
            return ToolError(ToolErrorCode.FAILED, {"reason": "too_large"})
        body = text_bytes(arguments.content)
        if len(body) > CONTENT_MAX:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "content"})
        return PlannedEffect(
            (str(record.id),),
            {
                "name": record.name,
                "content": arguments.content,
                "size_bytes": len(body),
                "created": False,
            },
        )

    async def preview(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        """The card: a new file's name and folder, or which existing file changes."""
        if bool(planned.data.get("created")):
            return await self._preview_create(planned, context)
        data = planned.data
        return Preview(
            words.WRITE.key,
            {"name": str(data["name"]), "content": str(data["content"])},
        )

    async def _preview_create(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        """The card: the new file's name, its folder, and its text as the body."""
        data = planned.data
        raw = data.get("folder_id")
        folder = None if raw is None else await self._folder(context, UUID(str(raw)))
        params = {"name": str(data["name"]), "content": str(data["content"])}
        if folder is None:
            return Preview(words.CREATE.key, params)
        return Preview(words.CREATE_IN.key, {**params, "folder": folder})

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[TextFile]:
        """Store the text, then its row or the changed one, once per item key."""
        if bool(planned.data.get("created")):
            return await self._execute_create(planned, context, key)
        return await self._execute_replace(planned, context, key)

    async def _execute_create(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[TextFile]:
        """Store the new file's text, then its row, once per item key."""
        principal = person(context)
        data = planned.data
        file_id = UUID(str(data["file_id"]))
        name = str(data["name"])
        content_type = content_type_of(name)
        body = text_bytes(str(data["content"]))
        raw_folder = data.get("folder_id")
        folder_id = None if raw_folder is None else UUID(str(raw_folder))
        try:
            limit = await self._content.limit(principal)
        except AppError as error:
            return ToolResult(error=tool_error(error))
        object_key = self._content.key(principal.user_id, file_id)
        try:
            await self._content.store(principal, object_key, body, content_type)
        except AppError as error:
            return ToolResult(error=tool_error(error))
        except StorageRejectedError:
            return ToolResult.failed(ToolErrorCode.FAILED, reason="storage_rejected")

        async def effect(session: AsyncSession) -> TextFile:
            record = await self._content.add(
                session,
                principal,
                file_id,
                (name, content_type, folder_id, body),
                limit,
            )
            return TextFile(
                file_id=record.id,
                name=record.name,
                size_bytes=record.size_bytes,
                folder_id=record.folder_id,
                created=True,
            )

        async def cleanup() -> None:
            with suppress(Exception):
                await self._content.forget(principal, object_key)

        return await self._apply(context, (key, WRITE.name), TextFile, effect, cleanup)

    async def _execute_replace(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[TextFile]:
        """Store the new text, then change the row, once per item key."""
        principal = person(context)
        file_id = UUID(planned.targets[0])
        body = text_bytes(str(planned.data["content"]))
        prepared = await self._prepare_replace(principal, context, file_id)
        if isinstance(prepared, ToolResult):
            return prepared
        limit, old_key, old, content_type = prepared
        try:
            await self._content.store(principal, old_key, body, content_type)
        except AppError as error:
            return ToolResult(error=tool_error(error))
        except StorageRejectedError:
            return ToolResult.failed(ToolErrorCode.FAILED, reason="storage_rejected")

        async def effect(session: AsyncSession) -> TextFile:
            changed = await self._content.replace(session, principal, file_id, body, limit)
            return TextFile(
                file_id=changed.id,
                name=changed.name,
                size_bytes=changed.size_bytes,
                folder_id=changed.folder_id,
                created=False,
            )

        async def cleanup() -> None:
            with suppress(Exception):
                await self._content.store(principal, old_key, old, content_type)

        return await self._apply(context, (key, WRITE.name), TextFile, effect, cleanup)

    async def _prepare_replace(
        self,
        principal: Principal,
        context: ToolContext,
        file_id: UUID,
    ) -> tuple[int | None, str, bytes, str] | ToolResult[TextFile]:
        """The limit, the old key and bytes, and the type; or the refusal before any write."""
        try:
            limit = await self._content.limit(principal)
        except AppError as error:
            return ToolResult(error=tool_error(error))
        async with self._transactions.begin(context.scope, read_only=True) as session:
            record = await self._content.file(session, principal, file_id)
        if record is None:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        if not plain_text(record.name) or record.size_bytes > CONTENT_MAX:
            return ToolResult.failed(ToolErrorCode.FAILED, reason="not_text")
        try:
            old = await self._content.read(principal, record.object_key)
        except ObjectNotFoundError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        except AppError as error:
            return ToolResult(error=tool_error(error))
        return limit, record.object_key, old, record.content_type

    async def _apply[O: BaseModel](
        self,
        context: ToolContext,
        item: tuple[str, str],
        output: type[O],
        effect: Effect[O],
        cleanup: Cleanup,
    ) -> ToolResult[O]:
        """The effect once per item key, or its tool error after the bytes are put back."""
        key, tool = item
        try:
            async with self._transactions.begin(context.scope) as session:
                outcome = await self._items.once(
                    session, (key, tool, 1), output, lambda: effect(session)
                )
        except AppError as error:
            await cleanup()
            return ToolResult(error=tool_error(error))
        except StorageRejectedError:
            await cleanup()
            return ToolResult.failed(ToolErrorCode.FAILED, reason="storage_rejected")
        except Exception:
            await cleanup()
            raise
        return ToolResult(outcome)

    async def _folder(self, context: ToolContext, folder_id: UUID) -> str | None:
        """The name of one of the person's folders, or None."""
        principal = person(context)
        async with self._transactions.begin(context.scope, read_only=True) as session:
            record = await self._content.folder(session, principal.user_id, folder_id)
        return None if record is None else record.name
