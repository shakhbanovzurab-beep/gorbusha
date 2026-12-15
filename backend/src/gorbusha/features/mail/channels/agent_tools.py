"""Leo's `mail` toolset: the account mailbox's messages (G8.12, ADR 0100).

Reads go over the account's mirror: search a folder and open one message with its text and
attachment names. Writes are planned, previewed and applied once per item key. The account
comes from the thread; the mailbox password never leaves the mail service.
"""

from http import HTTPStatus
from typing import cast
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.application.facts import (
    FlagChange,
    MailView,
    MessageFacts,
    SearchFilter,
)
from gorbusha.features.mail.application.manager_files import manager_files
from gorbusha.features.mail.application.sending import Envelope
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels import agent_previews as words
from gorbusha.features.mail.channels.agent_specs import (
    BODY_CAP,
    DELETE_MAIL,
    FLAG,
    FOLDERS,
    MOVE,
    READ,
    SEARCH,
    SEND,
    DeleteMail,
    FlagMail,
    FolderItem,
    FoldersOutput,
    ListFolders,
    MailItem,
    MailSearchOutput,
    MailWritten,
    MoveMail,
    ReadMail,
    ReadMailOutput,
    SearchMail,
    SendMail,
)

type Writes = SendMail | MoveMail | DeleteMail | FlagMail


def _strings(data: dict[str, JsonValue], key: str) -> list[str]:
    raw = data.get(key)
    return [str(item) for item in raw] if isinstance(raw, list) else []


def _item(item: MessageFacts) -> MailItem:
    return MailItem(
        id=item.id,
        subject=item.subject,
        from_name=item.from_name,
        from_address=item.from_address,
        sent_at=item.sent_at,
        snippet=item.snippet,
        seen=item.seen,
        has_attachments=item.has_attachments,
    )


def mail_tools(mail: MailServices, items: ActionItems) -> tuple[AgentTool, ...]:
    """The bound reads and writes of Leo's `mail` toolset."""

    async def search(arguments: SearchMail, context: ToolContext) -> ToolResult[MailSearchOutput]:
        return await _search(mail, arguments, context)

    async def read(arguments: ReadMail, context: ToolContext) -> ToolResult[ReadMailOutput]:
        return await _read(mail, arguments, context)

    async def folders(arguments: ListFolders, context: ToolContext) -> ToolResult[FoldersOutput]:
        return await _folders(mail, arguments, context)

    async def plan(arguments: Writes, context: ToolContext) -> PlannedEffect | ToolError:
        return await _plan(mail, arguments, context)

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[MailWritten]:
        return await _execute(mail, items, (planned, context, key))

    return (
        ReadTool(SEARCH, search),
        ReadTool(READ, read),
        ReadTool(FOLDERS, folders),
        WriteTool(SEND, plan, _preview, execute),
        WriteTool(MOVE, plan, _preview, execute),
        WriteTool(DELETE_MAIL, plan, _preview, execute),
        WriteTool(FLAG, plan, _preview, execute),
    )


async def _search(
    mail: MailServices, arguments: SearchMail, context: ToolContext
) -> ToolResult[MailSearchOutput]:
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    wanted = SearchFilter(
        view=MailView.ALL if arguments.query else MailView.INBOX, query=arguments.query or None
    )
    try:
        page = await mail.reads.page(org, wanted, None, arguments.limit)
    except AppError:
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)
    return ToolResult(MailSearchOutput(messages=[_item(item) for item in page.items]))


async def _read(
    mail: MailServices, arguments: ReadMail, context: ToolContext
) -> ToolResult[ReadMailOutput]:
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    try:
        detail = await mail.reads.message(org, arguments.message_id)
    except AppError:
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)
    head = _item(detail.summary)
    return ToolResult(
        ReadMailOutput(
            **head.model_dump(),
            to=[item.address for item in detail.summary.to],
            cc=[item.address for item in detail.summary.cc],
            body=detail.body_text[:BODY_CAP],
            attachments=[item.filename for item in detail.attachments if not item.inline],
        )
    )


async def _folders(
    mail: MailServices, arguments: ListFolders, context: ToolContext
) -> ToolResult[FoldersOutput]:
    del arguments
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    found = await mail.reads.folders(org)
    return ToolResult(
        FoldersOutput(
            folders=[
                FolderItem(id=f.id, name=f.name, role=f.role, unread=f.unread, total=f.total)
                for f in found
            ]
        )
    )


async def _plan(
    mail: MailServices, arguments: Writes, context: ToolContext
) -> PlannedEffect | ToolError:
    """The mail write frozen with its recipients or its message."""
    org = context.scope.org_id
    if org is None:
        return ToolError(ToolErrorCode.FORBIDDEN)
    if isinstance(arguments, SendMail):
        to = ", ".join(arguments.to)
        data: dict[str, JsonValue] = {
            "action": "send",
            "subject": arguments.subject,
            "to": to,
            "text": arguments.text,
            "to_addresses": cast(JsonValue, arguments.to),
            "cc": cast(JsonValue, arguments.cc),
            "file_ids": cast(JsonValue, [str(item) for item in arguments.attachment_file_ids]),
        }
        return PlannedEffect((to,), data, org_id=org)
    try:
        found = await mail.reads.message(org, arguments.message_id)
    except AppError:
        return ToolError(ToolErrorCode.NOT_FOUND)
    data = {
        "subject": found.summary.subject,
        "to": None,
        "text": None,
        "message_id": str(arguments.message_id),
    }
    if isinstance(arguments, FlagMail):
        data.update(action="flag", seen=arguments.seen, starred=arguments.starred)
    elif isinstance(arguments, MoveMail):
        data.update(action="move", folder_id=str(arguments.folder_id))
    else:
        data.update(action="delete")
    return PlannedEffect((str(arguments.message_id),), data, org_id=org)


async def _preview(planned: PlannedEffect, context: ToolContext) -> Preview:
    """The action, subject, recipient and text shown on the approval card."""
    del context
    data = dict(planned.data)
    raw_text, raw_to = data.get("text"), data.get("to")
    return Preview(
        words.MESSAGE.key,
        {
            "action": str(data.get("action")),
            "subject": str(data.get("subject")),
            "to": raw_to if isinstance(raw_to, str) else None,
            "text": raw_text if isinstance(raw_text, str) else None,
        },
    )


async def _execute(
    mail: MailServices, items: ActionItems, call: tuple[PlannedEffect, ToolContext, str]
) -> ToolResult[MailWritten]:
    """The planned send, move, flag or delete applied once for the item's key."""
    planned, context, key = call
    org, user = context.scope.org_id, context.scope.user_id
    if org is None or user is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    data = dict(planned.data)
    action = str(data["action"])
    message_id = None if data.get("message_id") is None else UUID(str(data["message_id"]))

    async def effect() -> MailWritten:
        if action == "send":
            files = await manager_files(
                mail.transactions,
                mail.ports,
                context.scope,
                [UUID(item) for item in _strings(data, "file_ids")],
            )
            envelope = Envelope(
                tuple(_strings(data, "to_addresses")),
                tuple(_strings(data, "cc")),
                (),
                str(data["subject"]),
                "",
                str(data.get("text") or ""),
                None,
            )
            await mail.sending.send(org, envelope, files, "")
            return MailWritten(action="send", message_id=None, folder_id=None)
        if message_id is None:
            raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
        if action == "move":
            folder_id = UUID(str(data["folder_id"]))
            await mail.changes.move(org, [message_id], folder_id)
            return MailWritten(action="move", message_id=message_id, folder_id=folder_id)
        if action == "flag":
            seen, starred = data.get("seen"), data.get("starred")
            change = FlagChange(
                seen=None if seen is None else bool(seen),
                starred=None if starred is None else bool(starred),
            )
            await mail.changes.flag(org, [message_id], change)
            return MailWritten(action="flag", message_id=message_id, folder_id=None)
        await mail.changes.remove(org, [message_id])
        return MailWritten(action="delete", message_id=message_id, folder_id=None)

    async with mail.transactions.begin(context.scope) as session:
        outcome = await items.once(session, (key, f"mail.{action}", 1), MailWritten, effect)
    return ToolResult(outcome)
