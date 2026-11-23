"""A one-shot rebuild a command or another slice may ask analytics to run (G6.5)."""

from typing import Protocol

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


class AnalyticsMaintenance(Protocol):
    """Rebuilds and reconciles the dashboards from source, for one home or both."""

    async def rebuild(self, home: Home, days: int) -> int:
        """Rebuild the last days of one home and check them; how many account-days drifted."""
        ...

    async def rebuild_ecosystem(self, days: int) -> None:
        """Rebuild the operator's combined days from both homes."""
        ...


ANALYTICS_MAINTENANCE: PortKey[AnalyticsMaintenance] = PortKey("analytics.maintenance")
