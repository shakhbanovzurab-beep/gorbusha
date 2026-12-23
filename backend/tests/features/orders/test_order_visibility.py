"""Hidden orders stay hidden from Leo's SQL analytics and keep the other side's view."""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.channels.agent_query import QueryArgs, query_tool
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.channels.agent_detail import OrderDetailArgs, detail_tool
from gorbusha.features.orders.contracts.events import ORDERS_EVENTS
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATAR_URLS, PUBLIC_ACCOUNTS
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.fakes import NoAvatars
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess

SQL = (
    "SELECT count(*)::int AS orders, count(DISTINCT oi.order_id)::int AS lines "
    "FROM orders o LEFT JOIN order_items oi ON oi.order_id = o.id"
)


def tool_context(org: uuid.UUID, user: uuid.UUID | None = None) -> ToolContext:
    return ToolContext(
        TenancyScope(user or uuid.uuid4(), org),
        uuid.uuid4(),
        datetime.now(UTC) + timedelta(seconds=30),
    )


async def test_store_hides_an_order_from_sql_and_detail_while_supplier_keeps_it(
    db: DatabaseAccess,
) -> None:
    store, user, offers = await seed(db)
    supplier, product = offers[0]
    drafts, sender, views = services(db)
    placed = []
    for quantity in (1, 2):
        draft = await drafts.create(store, user)
        await drafts.add_items(store, draft.id, [AddLine(supplier, product, quantity)])
        [order] = await sender.send(store, user, draft.id)
        placed.append(order)
    store_actor = ActorContext(store, user, AccountKind.STORE)
    supplier_actor = ActorContext(supplier, uuid.uuid4(), AccountKind.SUPPLIER)

    await views.bulk_delete(store_actor, (placed[0].id,))

    assert [order.id for order in await views.list_orders(store_actor)] == [placed[1].id]
    assert len(await views.list_orders(supplier_actor)) == 2
    directory = PortDirectory()
    directory.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            PUBLIC_ACCOUNTS.bind(AccountDirectory()),
            ACCOUNT_AVATAR_URLS.bind(NoAvatars()),
        ]
    )
    query = query_tool(db.transactions, directory, BusinessCalendar.named("Europe/Moscow"))
    store_sql = await query.run(QueryArgs(sql=SQL), tool_context(store, user))
    supplier_sql = await query.run(QueryArgs(sql=SQL), tool_context(supplier))

    assert store_sql.output is not None
    assert store_sql.output.rows == [{"orders": 1, "lines": 1}]
    assert supplier_sql.output is not None
    assert supplier_sql.output.rows == [{"orders": 2, "lines": 2}]

    detail = detail_tool(db.transactions, directory, EventOutbox(EventTypes(ORDERS_EVENTS)))
    shown = await detail.run(OrderDetailArgs(order_id=placed[1].id), tool_context(store, user))
    hidden = await detail.run(OrderDetailArgs(order_id=placed[0].id), tool_context(store, user))

    assert shown.output is not None
    assert (shown.output.counterparty, shown.output.counterparty_role) == (
        "Поставщик А",
        "supplier",
    )
    assert hidden.error is not None
    assert hidden.error.code is ToolErrorCode.NOT_FOUND
