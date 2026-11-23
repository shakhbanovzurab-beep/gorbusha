"""The fact that a projected day disagreed with its source (G6.5)."""

from datetime import date
from typing import ClassVar

from gorbusha.core.events.domain_event import DomainEvent


class ProjectionDrift(DomainEvent):
    """Reconciliation found accounts whose projected numbers were not the source's."""

    event_type: ClassVar[str] = "analytics.projection.drift"
    version: ClassVar[int] = 1

    day: date
    accounts: int
