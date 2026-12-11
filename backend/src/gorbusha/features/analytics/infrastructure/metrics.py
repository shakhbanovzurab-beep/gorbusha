"""Analytics' metric: a reconciliation that found the projection behind its source."""

from typing import Final

from prometheus_client import CollectorRegistry, Counter

DRIFT: Final = "gorbusha_analytics_projection_drift_total"


class AnalyticsMetrics:
    """The drift counter; any increase is a ticket (the alert is the event)."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._drift = Counter(
            DRIFT,
            "Accounts whose projected day disagreed with the source on reconciliation",
            [],
            registry=registry,
        )

    def drifted(self, accounts: int) -> None:
        """Record that many accounts of one day disagreed with the source."""
        self._drift.inc(accounts)

    def value(self) -> float:
        """How many accounts have ever been found behind the source, for a test or a log."""
        return float(self._drift._value.get())
