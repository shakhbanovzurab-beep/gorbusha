"""The kinds of push a person can switch on or off."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from gorbusha.features.notifications.domain.errors import NotificationRuleError


class NotificationCategory(StrEnum):
    """A kind of push notification; the value is also a preference column."""

    MESSAGES = "messages"
    CALLS = "calls"
    ORDERS = "orders"
    SUPPORT = "support"
    ANNOUNCEMENTS = "announcements"


CATEGORIES: Final = tuple(NotificationCategory)
CATEGORY_FIELDS: Final[Mapping[NotificationCategory, str]] = MappingProxyType(
    {
        NotificationCategory.MESSAGES: "messages",
        NotificationCategory.CALLS: "calls",
        NotificationCategory.ORDERS: "orders",
        NotificationCategory.SUPPORT: "support",
        NotificationCategory.ANNOUNCEMENTS: "announcements",
    }
)


@dataclass(frozen=True, slots=True)
class NotificationPreferences:
    """A person's switches; a row that does not exist means every switch is on."""

    messages: bool = True
    calls: bool = True
    orders: bool = True
    support: bool = True
    announcements: bool = True

    def allows(self, category: NotificationCategory) -> bool:
        """Whether this category is allowed."""
        return bool(getattr(self, CATEGORY_FIELDS[category]))

    def with_changes(self, changes: Mapping[str, object]) -> NotificationPreferences:
        """The preferences after the named switches; unknown names and non-bools are refused."""
        allowed = set(CATEGORY_FIELDS.values())
        values = asdict(self)
        for name, value in changes.items():
            if name not in allowed:
                raise NotificationRuleError("notification_preference_unknown")
            if type(value) is not bool:
                raise NotificationRuleError("notification_preference_invalid")
            values[name] = value
        return NotificationPreferences(**values)
