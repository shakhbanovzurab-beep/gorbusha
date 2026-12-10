"""Analytics' metric: a reconciliation that found the projection behind its source."""

from typing import Final

from prometheus_client import CollectorRegistry, Counter

from gorbusha.core.kernel.homes import Home, active_homes

DRIFT: Final = "gorbusha_analytics_projection_drift_total"


class AnalyticsMetrics:
    """The drift counter, by home; any increase is a ticket (the alert is the event)."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._drift = Counter(
            DRIFT,
            "Accounts whose projected day disagreed with the source on reconciliation",
            ["home"],
            registry=registry,
        )
        for home in active_homes():
            self._drift.labels(home=home.value)

    def drifted(self, home: Home, accounts: int) -> None:
        """Record that many accounts of one home's day disagreed with the source."""
        self._drift.labels(home=home.value).inc(accounts)

    def value(self, home: Home) -> float:
        """How many accounts have ever been found behind the source, for a test or a log."""
        return float(self._drift.labels(home=home.value)._value.get())
