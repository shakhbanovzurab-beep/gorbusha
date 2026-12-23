"""The account's tool switches as other slices see them (ADR 0083, ADR 0125)."""

from collections.abc import Mapping
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import Cardinality, PortKey

# Товары поставщиков в витрине магазина; у поставщика этого инструмента нет.
ON_DEMAND: Final = "on_demand"


class AccountTools(Protocol):
    """A slice whose own state follows a tool switch."""

    async def tools_changed(
        self, session: AsyncSession, org_id: UUID, modules: Mapping[str, bool]
    ) -> None:
        """Follow the account's new switches in the transaction that saves them."""
        ...


ACCOUNT_TOOLS: PortKey[AccountTools] = PortKey("workspaces.account_tools", Cardinality.MANY)
