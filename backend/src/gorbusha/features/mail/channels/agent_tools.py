"""Leo's `mail` toolset: the account mailbox's messages (G8.12).

Two reads over the account's IMAP mirror: search a folder and open one message with its
text and attachment names. The account comes from the thread; the mailbox password never
leaves the mail service.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Final, cast
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.application.mail import FlagChange, Mail, SendRequest
from gorbusha.features.mail.channels import agent_previews as words

TOOLSET: Final = "mail"
BUDGET: Final = 4_000
BODY_CAP: Final = 6_000


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class SearchMail(Strict):
    query: str = Field(
        default="", max_length=200, description="Words of the subject, sender or preview."
    )
    limit: int = Field(default=10, ge=1, le=30, description="How many messages to return.")


class MailItem(BaseModel):
    id: UUID = Field(description="The message's id.")
    subject: str = Field(description="Its subject.")
    from_name: str = Field(description="The sender's name.")
    from_address: str = Field(description="The sender's address.")
    sent_at: datetime = Field(description="When it was sent.")
    snippet: str = Field(description="Its first words.")
    seen: bool = Field(description="Whether it has been read.")
    has_attachments: bool = Field(description="Whether it carries files.")


class MailSearchOutput(BaseModel):
    messages: list[MailItem] = Field(description="Messages, newest first.")


class ReadMail(Strict):
    message_id: UUID = Field(description="The message id from mail.search.")


class ReadMailOutput(MailItem):
    to: list[str] = Field(description="The recipients' addresses.")
    cc: list[str] = Field(description="The copied addresses.")
    body: str = Field(description="The message's text, cut to a readable length.")
    attachments: list[str] = Field(description="The attachment filenames.")


class ListFolders(Strict):
    """The mailbox has no arguments here."""


class FolderItem(BaseModel):
    id: UUID = Field(description="The folder's id, for mail.move.")
    name: str = Field(description="Its name.")
    role: str = Field(description="Its role: inbox, sent, trash or another.")
    unread: int = Field(description="Unread messages in it.")
    total: int = Field(description="Messages in it.")


class FoldersOutput(BaseModel):
    folders: list[FolderItem] = Field(description="The mailbox's folders.")


class SendMail(Strict):
    to: list[str] = Field(min_length=1, max_length=50, description="Recipients' addresses.")
    cc: list[str] = Field(default_factory=list, max_length=50, description="Copied addresses.")
    subject: str = Field(min_length=1, max_length=1000, description="The subject.")
    text: str = Field(min_length=1, max_length=200_000, description="The plain-text body.")
    attachment_file_ids: list[UUID] = Field(
        default_factory=list, max_length=20, description="The user's file ids to attach."
    )


class MoveMail(Strict):
    message_id: UUID = Field(description="The message's id from mail.search.")
    folder_id: UUID = Field(description="The target folder id from mail.folders.")


class DeleteMail(Strict):
    message_id: UUID = Field(description="The message's id from mail.search.")


class FlagMail(Strict):
    message_id: UUID = Field(description="The message's id from mail.search.")
    seen: bool | None = Field(default=None, description="Mark it read or unread.")
    starred: bool | None = Field(default=None, description="Star or unstar it.")


class MailWritten(BaseModel):
    action: str = Field(description="send, move or delete.")
    message_id: UUID | None = Field(description="The message touched, when there is one.")
    folder_id: UUID | None = Field(description="The folder it moved to, when it moved.")


SEARCH: Final = ToolSpec(
    name="mail.search",
    toolset=TOOLSET,
    description=(
        "Search the account's inbox, newest first: subjects, senders, dates and previews. "
        "Use it to find a letter, a thread with a supplier or a request."
    ),
    input=SearchMail,
    output=MailSearchOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=8),
)
READ: Final = ToolSpec(
    name="mail.read",
    toolset=TOOLSET,
    description=(
        "Open one message from mail.search: its recipients, text and attachment names. Use "
        "it to read an agreement, a request or the details of a letter."
    ),
    input=ReadMail,
    output=ReadMailOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=8),
)
FOLDERS: Final = ToolSpec(
    name="mail.folders",
    toolset=TOOLSET,
    description="List the mailbox's folders with their ids, roles and unread counts.",
    input=ListFolders,
    output=FoldersOutput,
    effect=ToolEffect.READ,
    result_budget=1_000,
    timeout=timedelta(seconds=5),
)
SEND: Final = ToolSpec(
    name="mail.send",
    toolset=TOOLSET,
    description=(
        "Send an email from the account's mailbox, optionally with the user's files attached. "
        "The person approves a card with the recipients, subject and body first."
    ),
    input=SendMail,
    output=MailWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("mail",),
    result_budget=600,
    timeout=timedelta(seconds=30),
    previews=(words.MESSAGE,),
)
MOVE: Final = ToolSpec(
    name="mail.move",
    toolset=TOOLSET,
    description=(
        "Move one message to another folder. The person approves the card with the subject "
        "and the folder first."
    ),
    input=MoveMail,
    output=MailWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("mail",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(words.MESSAGE,),
)
DELETE_MAIL: Final = ToolSpec(
    name="mail.delete",
    toolset=TOOLSET,
    description=(
        "Delete one message from the mailbox. The person approves the card with its subject first."
    ),
    input=DeleteMail,
    output=MailWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=("mail",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(words.MESSAGE,),
)
FLAG: Final = ToolSpec(
    name="mail.flag",
    toolset=TOOLSET,
    description=(
        "Mark a message read or unread, or star it. The person approves the card with its "
        "subject first."
    ),
    input=FlagMail,
    output=MailWritten,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("mail",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(words.MESSAGE,),
)
MAIL_TOOLS: Final = (SEARCH, READ, FOLDERS, SEND, MOVE, DELETE_MAIL, FLAG)


def _strings(data: dict[str, JsonValue], key: str) -> list[str]:
    """A list parameter as strings; anything else is empty."""
    raw = data.get(key)
    return [str(item) for item in raw] if isinstance(raw, list) else []


@dataclass(frozen=True, slots=True)
class _Mail:
    """The mailbox service and transaction services one bound toolset shares."""

    mail: Mail
    items: ActionItems
    transactions: HomeTransactions


async def _search_mail(
    arguments: SearchMail, context: ToolContext, mailbox: _Mail
) -> ToolResult[MailSearchOutput]:
    """The messages matching the words, newest first."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    try:
        found = await mailbox.mail.messages(
            context.scope.home,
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
        found = await mailbox.mail.message(context.scope.home, org, arguments.message_id)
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
    found = await mailbox.mail.folders(context.scope.home, org)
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
        found = await mailbox.mail.message(context.scope.home, org, arguments.message_id)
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
                    context.scope.home,
                    org,
                    user,
                    SendRequest(tuple(to), tuple(cc), subject, text, None, tuple(files)),
                )
                return MailWritten(action="send", message_id=None, folder_id=None)
            if action == "move" and message_id is not None and folder_id is not None:
                moved = await mailbox.mail.move(context.scope.home, org, message_id, folder_id)
                return MailWritten(action="move", message_id=moved.id, folder_id=folder_id)
            if action == "flag" and message_id is not None:
                await mailbox.mail.set_flags(
                    context.scope.home,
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
            await mailbox.mail.set_flags(
                context.scope.home, org, message_id, FlagChange(deleted=True)
            )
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


def mail_tools(
    mail: Mail, items: ActionItems, transactions: HomeTransactions
) -> tuple[AgentTool, ...]:
    """The bound reads and writes of Leo's `mail` toolset."""
    mailbox = _Mail(mail=mail, items=items, transactions=transactions)
    return (*_mail_reads(mailbox), *_mail_writes(mailbox))
