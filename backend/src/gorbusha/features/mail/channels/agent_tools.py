"""Leo's `mail` toolset: the account mailbox's messages (G8.12).

Two reads over the account's IMAP mirror: search a folder and open one message with its
text and attachment names. The account comes from the thread; the mailbox password never
leaves the mail service.
"""

from dataclasses import dataclass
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
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.application.mail import FlagChange, Mail, SendRequest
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


def _strings(data: dict[str, JsonValue], key: str) -> list[str]:
    """A list parameter as strings; anything else is empty."""
    raw = data.get(key)
    return [str(item) for item in raw] if isinstance(raw, list) else []


@dataclass(frozen=True, slots=True)
class _Mail:
    """The mailbox service and transaction services one bound toolset shares."""

    mail: Mail
    items: ActionItems
    transactions: Transactions


async def _search_mail(
    arguments: SearchMail, context: ToolContext, mailbox: _Mail
) -> ToolResult[MailSearchOutput]:
    """The messages matching the words, newest first."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    try:
        found = await mailbox.mail.messages(
            org,
            folder_id=None,
            query=arguments.query or None,
            limit=arguments.limit,
        )
    except AppError:
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)
    return ToolResult(
        MailSearchOutput(
            messages=[
                MailItem(
                    id=item.id,
                    subject=item.subject,
                    from_name=item.from_name,
                    from_address=item.from_address,
                    sent_at=item.sent_at,
                    snippet=item.snippet,
                    seen=item.seen,
                    has_attachments=item.has_attachments,
                )
                for item in found
            ]
        )
    )


async def _read_mail(
    arguments: ReadMail, context: ToolContext, mailbox: _Mail
) -> ToolResult[ReadMailOutput]:
    """One message with its recipients, text and attachment names."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    try:
        found = await mailbox.mail.message(org, arguments.message_id)
    except AppError:
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)
    detail = found
    return ToolResult(
        ReadMailOutput(
            id=detail.summary.id,
            subject=detail.summary.subject,
            from_name=detail.summary.from_name,
            from_address=detail.summary.from_address,
            sent_at=detail.summary.sent_at,
            snippet=detail.summary.snippet,
            seen=detail.summary.seen,
            has_attachments=detail.summary.has_attachments,
            to=[item.address for item in detail.summary.to],
            cc=[item.address for item in detail.summary.cc],
            body=detail.body_text[:BODY_CAP],
            attachments=[item.filename for item in detail.attachments],
        )
    )


async def _folders(
    arguments: ListFolders, context: ToolContext, mailbox: _Mail
) -> ToolResult[FoldersOutput]:
    """The mailbox's folders with their ids, roles and counts."""
    del arguments
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    found = await mailbox.mail.folders(org)
    return ToolResult(
        FoldersOutput(
            folders=[
                FolderItem(
                    id=item.id,
                    name=item.name,
                    role=item.role,
                    unread=item.unread,
                    total=item.total,
                )
                for item in found
            ]
        )
    )


async def _plan(
    arguments: SendMail | MoveMail | DeleteMail | FlagMail,
    context: ToolContext,
    mailbox: _Mail,
) -> PlannedEffect | ToolError:
    """The mail write frozen with its recipients or its message."""
    org = context.scope.org_id
    if org is None:
        return ToolError(ToolErrorCode.FORBIDDEN)
    if isinstance(arguments, SendMail):
        action = "send"
        subject, to, text = arguments.subject, ", ".join(arguments.to), arguments.text
        data: dict[str, JsonValue] = {
            "action": action,
            "subject": subject,
            "to": to,
            "text": text,
            "to_addresses": cast(JsonValue, arguments.to),
            "cc": cast(JsonValue, arguments.cc),
            "file_ids": cast(JsonValue, [str(item) for item in arguments.attachment_file_ids]),
        }
        return PlannedEffect((to,), data, org_id=org)
    try:
        found = await mailbox.mail.message(org, arguments.message_id)
    except AppError:
        return ToolError(ToolErrorCode.NOT_FOUND)
    subject = found.summary.subject
    if isinstance(arguments, FlagMail):
        action = "flag"
        data = {
            "action": action,
            "subject": subject,
            "to": None,
            "text": None,
            "message_id": str(arguments.message_id),
            "seen": arguments.seen,
            "starred": arguments.starred,
        }
        return PlannedEffect((str(arguments.message_id),), data, org_id=org)
    if isinstance(arguments, MoveMail):
        action, folder, message_id = "move", str(arguments.folder_id), str(arguments.message_id)
        data = {
            "action": action,
            "subject": subject,
            "to": None,
            "text": None,
            "message_id": message_id,
            "folder_id": folder,
        }
        return PlannedEffect((message_id,), data, org_id=org)
    action, message_id = "delete", str(arguments.message_id)
    data = {
        "action": action,
        "subject": subject,
        "to": None,
        "text": None,
        "message_id": message_id,
    }
    return PlannedEffect((message_id,), data, org_id=org)


async def _preview(planned: PlannedEffect, context: ToolContext) -> Preview:
    """The action, subject, recipient and text shown on the approval card."""
    del context
    data = dict(planned.data)
    raw_text = data.get("text")
    raw_to = data.get("to")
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
    planned: PlannedEffect, context: ToolContext, key: str, mailbox: _Mail
) -> ToolResult[MailWritten]:
    """The planned send, move, flag or delete applied once for the item's key."""
    org, user = context.scope.org_id, context.scope.user_id
    if org is None or user is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    data = dict(planned.data)
    action = str(data["action"])
    message_id = None if data.get("message_id") is None else UUID(str(data["message_id"]))
    folder_id = None if data.get("folder_id") is None else UUID(str(data["folder_id"]))
    to = _strings(data, "to_addresses")
    cc = _strings(data, "cc")
    files = [UUID(item) for item in _strings(data, "file_ids")]
    subject = str(data["subject"])
    text = str(data.get("text") or "")

    async with mailbox.transactions.begin(context.scope) as session:

        async def effect() -> MailWritten:
            if action == "send":
                await mailbox.mail.send(
                    org,
                    user,
                    SendRequest(tuple(to), tuple(cc), subject, text, None, tuple(files)),
                )
                return MailWritten(action="send", message_id=None, folder_id=None)
            if action == "move" and message_id is not None and folder_id is not None:
                moved = await mailbox.mail.move(org, message_id, folder_id)
                return MailWritten(action="move", message_id=moved.id, folder_id=folder_id)
            if action == "flag" and message_id is not None:
                await mailbox.mail.set_flags(
                    org,
                    message_id,
                    FlagChange(
                        seen=None if data.get("seen") is None else bool(data["seen"]),
                        starred=None if data.get("starred") is None else bool(data["starred"]),
                    ),
                )
                return MailWritten(action="flag", message_id=message_id, folder_id=None)
            if message_id is None:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            await mailbox.mail.set_flags(org, message_id, FlagChange(deleted=True))
            return MailWritten(action="delete", message_id=message_id, folder_id=None)

        outcome = await mailbox.items.once(session, (key, f"mail.{action}", 1), MailWritten, effect)
    return ToolResult(outcome)


def _mail_reads(mailbox: _Mail) -> tuple[AgentTool, ...]:
    """The search, read and folder reads."""

    async def search(arguments: SearchMail, context: ToolContext) -> ToolResult[MailSearchOutput]:
        return await _search_mail(arguments, context, mailbox)

    async def read(arguments: ReadMail, context: ToolContext) -> ToolResult[ReadMailOutput]:
        return await _read_mail(arguments, context, mailbox)

    async def folders(arguments: ListFolders, context: ToolContext) -> ToolResult[FoldersOutput]:
        return await _folders(arguments, context, mailbox)

    return (
        ReadTool(SEARCH, search),
        ReadTool(READ, read),
        ReadTool(FOLDERS, folders),
    )


def _mail_writes(mailbox: _Mail) -> tuple[AgentTool, ...]:
    """The send, move, delete and flag writes sharing one plan and preview."""

    async def plan(
        arguments: SendMail | MoveMail | DeleteMail | FlagMail, context: ToolContext
    ) -> PlannedEffect | ToolError:
        return await _plan(arguments, context, mailbox)

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[MailWritten]:
        return await _execute(planned, context, key, mailbox)

    return (
        WriteTool(SEND, plan, _preview, execute),
        WriteTool(MOVE, plan, _preview, execute),
        WriteTool(DELETE_MAIL, plan, _preview, execute),
        WriteTool(FLAG, plan, _preview, execute),
    )


def mail_tools(mail: Mail, items: ActionItems, transactions: Transactions) -> tuple[AgentTool, ...]:
    """The bound reads and writes of Leo's `mail` toolset."""
    mailbox = _Mail(mail=mail, items=items, transactions=transactions)
    return (*_mail_reads(mailbox), *_mail_writes(mailbox))
