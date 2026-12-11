"""Leo's SQL editor tool: a run comes back with its rows, not only on the screen (G1.6)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.channels.agent_tools import SqlInput, catalog_tools
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


async def test_a_sql_run_returns_its_rows_and_formatted_statement(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    await Vendors(db.transactions).create(store, "ООО Тест")
    tools = catalog_tools(
        db.transactions,
        PortDirectory(),
        cast("Any", None),
        cast("Any", None),
        cast("Any", None),
    )
    tool = next(item for item in tools if item.spec.name == "catalog.sql")
    assert isinstance(tool, ReadTool)
    context = ToolContext(
        TenancyScope(user, store),
        uuid.uuid4(),
        datetime.now(UTC) + timedelta(seconds=10),
    )

    result = await tool.run(SqlInput(action="run", sql="select name from vendors limit 5"), context)

    assert result.error is None
    assert result.output is not None
    assert result.output.error is None
    assert result.output.rows == [{"name": "ООО Тест"}]
    assert result.output.sql == "SELECT name\nFROM vendors\nLIMIT 5"
