"""A supplier reads its trade with one store (ADR 0098).

The store buys twice from the same supplier; the history counts both orders, the revenue of
the ones not cancelled, the products bought and the latest order — and another supplier sees
nothing of it. A store may not read a supplier's history at all.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.channels.agent_history import HistoryArgs, history_tool
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess


def as_account(org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(uuid.uuid4(), org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=10)
    )


async def test_a_supplier_reads_what_the_store_buys_from_it(db: DatabaseAccess) -> None:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    (supplier, product), (other, _) = offers
    for quantity in (2, 3):
        draft = await drafts.create(store, user)
        await drafts.add_items(store, draft.id, [AddLine(supplier, product, quantity)])
        await sender.send(store, user, draft.id)
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    tool = history_tool(db.transactions, ports)

    mine = await tool.run(HistoryArgs(store_id=store), as_account(supplier))
    theirs = await tool.run(HistoryArgs(store_id=store), as_account(other))
    by_store = await tool.run(HistoryArgs(store_id=store), as_account(store))

    assert mine.output is not None
    assert (mine.output.store, mine.output.orders) == ("Магазин", 2)
    assert mine.output.revenue == Decimal(1200 * 5)
    assert mine.output.average_order == Decimal(3000)
    assert [(p.name, p.units) for p in mine.output.top_products] == [("Phone", 5)]
    assert mine.output.days_since_last == 0
    assert theirs.output is not None
    assert theirs.output.orders == 0
    assert by_store.error is not None
    assert by_store.error.code is ToolErrorCode.FORBIDDEN
