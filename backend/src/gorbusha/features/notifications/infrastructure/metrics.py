"""Metrics of push delivery: bounded category and outcome labels only."""

from typing import Final, Literal

from prometheus_client import CollectorRegistry, Counter

from gorbusha.features.notifications.domain.categories import NotificationCategory

type DeliveryOutcome = Literal["sent", "retried", "failed", "expired", "suppressed"]
CATEGORY_LABELS: Final = tuple(category.value for category in NotificationCategory)


class NotificationMetrics:
    """Counts push deliveries by category and outcome."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._deliveries = Counter(
            "gorbusha_notifications_deliveries",
            "Push-уведомления по типу и исходу",
            ("category", "outcome"),
            registry=registry,
        )

    def counted(self, category: NotificationCategory | str, outcome: DeliveryOutcome) -> None:
        """One delivery reached an outcome."""
        category_label = str(category)
        if category_label not in CATEGORY_LABELS:
            category_label = "announcements"
        self._deliveries.labels(category=category_label, outcome=outcome).inc()
