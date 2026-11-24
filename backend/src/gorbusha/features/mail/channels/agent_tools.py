"""Leo's `mail` toolset: the account mailbox's messages (G8.12).

Two reads over the account's IMAP mirror: search a folder and open one message with its
text and attachment names. The account comes from the thread; the mailbox password never
leaves the mail service.
"""

from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.application.mail import Mail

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
MAIL_TOOLS: Final = (SEARCH, READ)


def mail_tools(
    mail: Mail,
) -> tuple[ReadTool[SearchMail, MailSearchOutput], ReadTool[ReadMail, ReadMailOutput]]:
    async def search(arguments: SearchMail, context: ToolContext) -> ToolResult[MailSearchOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        try:
            found = await mail.messages(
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

    async def read(arguments: ReadMail, context: ToolContext) -> ToolResult[ReadMailOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        try:
            found = await mail.message(context.scope.home, org, arguments.message_id)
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

    return (ReadTool(SEARCH, search), ReadTool(READ, read))
