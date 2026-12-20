"""`core.navigate` keeps a page's tab query and refuses anything unsafe (agent step 6)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import cast

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.application.result_pages import ResultPages
from gorbusha.features.agent.channels.agent_tools import NavigateInput, core_tools


def context(person: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(person), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30)
    )


async def test_navigate_opens_a_products_tab_and_refuses_an_unsafe_query() -> None:
    person = uuid.uuid4()
    tools = core_tools(cast("ResultPages", None))
    navigate = next(tool for tool in tools if tool.spec.name == "core.navigate")
    assert isinstance(navigate, ReadTool)

    opened = await navigate.run(NavigateInput(to="/app/products?tab=sources"), context(person))
    store = await navigate.run(NavigateInput(to="/store/my-products"), context(person))
    refused = await navigate.run(
        NavigateInput(to="/app/products?next=https://evil.example"), context(person)
    )

    assert opened.output is not None
    assert opened.output.to == "/app/products?tab=sources"
    assert store.output is not None
    assert store.output.to == "/store/my-products"
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.INVALID_ARGUMENTS
