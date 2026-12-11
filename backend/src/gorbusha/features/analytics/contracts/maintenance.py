"""A one-shot rebuild a command or another slice may ask analytics to run (G6.5)."""

from typing import Protocol

from gorbusha.core.ports.keys import PortKey


class AnalyticsMaintenance(Protocol):
    """Rebuilds and reconciles the dashboards from source."""

    async def rebuild(self, days: int) -> int:
        """Rebuild the last days of the database and check them; how many account-days drifted."""
        ...

    async def rebuild_ecosystem(self, days: int) -> None:
        """Rebuild the operator's combined days."""
        ...


ANALYTICS_MAINTENANCE: PortKey[AnalyticsMaintenance] = PortKey("analytics.maintenance")
