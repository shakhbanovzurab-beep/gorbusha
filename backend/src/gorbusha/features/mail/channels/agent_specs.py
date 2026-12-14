"""Leo's `mail` toolset as the model sees it: arguments, results and specs (G8.12).

A message's sender, subject and text are written by someone outside the account, so every
read carries the `mail` label: Leo wraps the result with it and the run's taint rises
(Leo §7.4) — no change prepared after it runs without the person's card (ADR 0098 LO-D1).
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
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
    provenance=Provenance.MAIL,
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
    provenance=Provenance.MAIL,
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
    description=("Move one message to another folder."),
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
    description=("Mark a message read or unread, or star it."),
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
