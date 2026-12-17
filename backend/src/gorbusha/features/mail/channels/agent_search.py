"""Leo's mailbox search, including the batch form of `mail.search` (G8.12)."""

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.mail.application.facts import MailView, MessageFacts, SearchFilter
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels.agent_specs import (
    MailItem,
    MailScope,
    MailSearchOutput,
    SearchMail,
)

MAX_SEARCHES: Final = 12
VIEW_BY_NAME: Final[dict[str, MailView]] = {
    "inbox": MailView.INBOX,
    "sent": MailView.SENT,
    "all": MailView.ALL,
    "trash": MailView.TRASH,
    "spam": MailView.SPAM,
    "archive": MailView.ARCHIVE,
}


def mail_item(item: MessageFacts) -> MailItem:
    """One message as `mail.search` and `mail.read` return it."""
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


def _views(scopes: list[MailScope], *, has_query: bool) -> tuple[MailView, ...]:
    """The mailbox views one query searches; empty scopes keep the old automatic choice."""
    if not scopes:
        return (MailView.ALL if has_query else MailView.INBOX,)
    found: list[MailView] = []
    for scope in scopes:
        view = VIEW_BY_NAME.get(scope)
        if scope == "auto":
            view = MailView.ALL if has_query else MailView.INBOX
        if view is None:
            continue
        if view not in found:
            found.append(view)
    return tuple(found)


def _queries(arguments: SearchMail) -> list[str]:
    """Every non-empty search phrase, trimmed and deduplicated."""
    found: list[str] = []
    for raw in (arguments.query, *arguments.queries):
        phrase = raw.strip()[:200]
        if phrase and phrase not in found:
            found.append(phrase)
    return found or [""]


async def search_mail(
    mail: MailServices, arguments: SearchMail, context: ToolContext
) -> ToolResult[MailSearchOutput]:
    """Search one or several phrases over one or several mailbox views."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    queries = _queries(arguments)
    scopes: list[MailScope] = list(arguments.scopes) or ["auto"]
    searches = sum(len(_views(scopes, has_query=bool(query))) for query in queries)
    if searches > MAX_SEARCHES:
        return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="queries, scopes")
    after = None
    if arguments.days is not None:
        after = datetime.now(UTC) - timedelta(days=arguments.days)
    sender = arguments.sender.strip() if arguments.sender and arguments.sender.strip() else None
    found: dict[UUID, MessageFacts] = {}
    for query in queries:
        for view in _views(scopes, has_query=bool(query)):
            wanted = SearchFilter(view=view, query=query or None, sender=sender, after=after)
            try:
                page = await mail.reads.page(org, wanted, None, arguments.limit)
            except AppError:
                return ToolResult.failed(ToolErrorCode.NOT_FOUND)
            for item in page.items:
                found.setdefault(item.id, item)
    newest = sorted(found.values(), key=lambda item: (item.sent_at, item.id), reverse=True)
    return ToolResult(
        MailSearchOutput(messages=[mail_item(item) for item in newest[: arguments.limit]])
    )
