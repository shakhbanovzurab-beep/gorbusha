"""Leo's batched mailbox search over the mirrored mailbox."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast

from redis.asyncio import Redis

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.reads import MailReads
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.channels.agent_search import search_mail
from gorbusha.features.mail.channels.agent_specs import SearchMail
from tests.features.mail.test_reads import mirrored
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


def context_of(org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(uuid.uuid4(), org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=10)
    )


async def test_search_merges_queries_scopes_and_sender_filters(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org, _ = await mirrored(db, valkey)
    mail = cast("MailServices", SimpleNamespace(reads=MailReads(db.transactions, UNUSED_OBJECTS)))
    context = context_of(org)

    batch = await search_mail(
        mail,
        SearchMail(queries=["Поставка", "скидки"], scopes=["inbox"], limit=10),
        context,
    )
    both = await search_mail(
        mail,
        SearchMail(query="Поставка", scopes=["inbox", "sent"], limit=10),
        context,
    )
    from_anna = await search_mail(
        mail,
        SearchMail(sender="anna@example.com", scopes=["inbox"], limit=10),
        context,
    )

    assert batch.output is not None
    assert [item.subject for item in batch.output.messages] == [
        "Скидки недели",
        "Re: Поставка iPhone 17",
        "Поставка iPhone 17",
    ]
    assert both.output is not None
    assert len(both.output.messages) == 3
    assert from_anna.output is not None
    assert {item.from_address for item in from_anna.output.messages} == {"anna@example.com"}
    assert len(from_anna.output.messages) == 2
