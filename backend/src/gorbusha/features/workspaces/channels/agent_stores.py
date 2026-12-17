"""Leo's `stores` read: the platform's registered shops (the supplier's directory).

The directory is the same one `/app/stores` shows: every store of the database,
filtered by a name, a city and an account status. It names shops, never their private rows.
"""

from datetime import datetime, timedelta
from typing import Final

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind
from gorbusha.features.workspaces.domain.accounts import AccountStatus

TOOLSET: Final = "stores"
BUDGET: Final = 4_000


class Strict(BaseModel):
    """Tool arguments: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ListStores(Strict):
    """Which stores to find."""

    query: str | None = Field(default=None, max_length=120, description="Words of a store's name.")
    city: str | None = Field(default=None, max_length=120, description="The store's city.")
    status: str | None = Field(
        default=None, description="The account status: active, suspended or another the API uses."
    )
    limit: int = Field(default=20, ge=1, le=50, description="How many stores to return.")


class StoreItem(BaseModel):
    """One registered store."""

    id: str = Field(description="The store account's id.")
    name: str = Field(description="The store's name.")
    city: str = Field(description="Its city.")
    phone: str = Field(description="Its phone.")
    status: str = Field(description="Its account status.")
    registered_at: datetime | None = Field(description="When it registered; null if unknown.")


class StoresOutput(BaseModel):
    """The stores found, and whether more match."""

    stores: list[StoreItem] = Field(description="The stores, by name.")
    more: bool = Field(description="Whether more match than were returned.")


LIST: Final = ToolSpec(
    name="stores.list",
    toolset=TOOLSET,
    description=(
        "Read the platform's registered stores for a supplier: names, cities, phones, statuses "
        "and registration dates. Filter by words of the name, a city or a status. Use it on "
        "the stores page and for questions about shops."
    ),
    input=ListStores,
    output=StoresOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
STORES_TOOLS: Final = (LIST,)


def stores_tools(
    transactions: Transactions, ports: PortDirectory
) -> tuple[ReadTool[ListStores, StoresOutput], ...]:
    """The bound store directory."""
    directory = StoreDirectory(transactions, ports)

    async def list_stores(arguments: ListStores, context: ToolContext) -> ToolResult[StoresOutput]:
        try:
            status = None if arguments.status is None else AccountStatus(arguments.status)
        except ValueError:
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="status")
        reader = ports.get(ACCOUNT_READER)
        async with transactions.begin(context.scope, read_only=True) as session:
            org_id = context.scope.org_id
            if org_id is not None:
                account = await reader.account(session, org_id)
                allowed = account is not None and account.kind is AccountKind.SUPPLIER
            elif context.scope.user_id is not None:
                memberships = await reader.memberships(session, context.scope.user_id)
                allowed = any(item.kind is AccountKind.SUPPLIER for item in memberships)
            else:
                allowed = False
        if not allowed:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        found = await directory.page(
            PageRequest(arguments.limit),
            query=arguments.query,
            city=arguments.city,
            status=status,
        )
        return ToolResult(
            StoresOutput(
                stores=[
                    StoreItem(
                        id=str(item.org_id),
                        name=item.name,
                        city=item.city,
                        phone=item.phone,
                        status=item.status.value,
                        registered_at=item.registered_at,
                    )
                    for item in found.items
                ],
                more=found.next_cursor is not None,
            )
        )

    return (ReadTool(LIST, list_stores),)
