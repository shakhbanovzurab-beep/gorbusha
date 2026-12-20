"""Notification wording in the person's language, with English as the fallback."""

from typing import Final

from gorbusha.core.i18n.locales import LOCALE_BY_CODE
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.message import NotificationMessage

_EN: Final[dict[str, dict[str, str]]] = {
    "test": {
        "title": "Gorbusha",
        "body": "Push notifications are set up on this device.",
    },
    "support": {
        "title": "Support replied",
        "body": "Request #{number} has a new reply.",
    },
    "message": {
        "title": "New message",
        "body": "You have a new message in Gorbusha.",
    },
    "order": {
        "title": "Order status changed",
        "body": "The order status is now “{status}”.",
    },
}
_RU: Final[dict[str, dict[str, str]]] = {
    "test": {
        "title": "Gorbusha",
        "body": "Push-уведомления настроены на этом устройстве.",
    },
    "support": {
        "title": "Ответ поддержки",
        "body": "В обращении #{number} новый ответ.",
    },
    "message": {
        "title": "Новое сообщение",
        "body": "У вас новое сообщение в Gorbusha.",
    },
    "order": {
        "title": "Статус заказа изменён",
        "body": "Новый статус заказа — «{status}».",
    },
}
_STATUS_EN: Final[dict[str, str]] = {
    "sent": "sent",
    "processing": "processing",
    "packed": "packed",
    "shipped": "shipped",
    "delivered": "delivered",
    "cancelled": "cancelled",
}
_STATUS_RU: Final[dict[str, str]] = {
    "sent": "отправлен",
    "processing": "в обработке",
    "packed": "упакован",
    "shipped": "передан в доставку",
    "delivered": "доставлен",
    "cancelled": "отменён",
}


def language_of(locale: str | None) -> str:
    """The wording language: Russian when the profile is Russian, English otherwise."""
    return "ru" if locale == "ru" and "ru" in LOCALE_BY_CODE else "en"


def push_test_message(locale: str | None) -> NotificationMessage:
    """The push sent by the test button."""
    return _message(
        "test", locale, "/app/dashboard", NotificationCategory.ANNOUNCEMENTS, "push-test"
    )


def support_reply_message(locale: str | None, number: int, panel: str) -> NotificationMessage:
    """A new support reply, opening the support screen of the person's panel."""
    url = "/store/support" if panel == "store" else "/app/support"
    text = "support"
    return _message(text, locale, url, NotificationCategory.SUPPORT, "support-reply", number=number)


def message_received(locale: str | None, panel: str) -> NotificationMessage:
    """A new messenger message, opening the messages screen."""
    url = "/store/messages" if panel == "store" else "/app/messages"
    return _message("message", locale, url, NotificationCategory.MESSAGES, "message")


def order_status_message(locale: str | None, panel: str, status: str) -> NotificationMessage:
    """An order status change, opening the orders screen."""
    url = "/store/orders" if panel == "store" else "/app/orders"
    labels = _STATUS_RU if language_of(locale) == "ru" else _STATUS_EN
    return _message(
        "order",
        locale,
        url,
        NotificationCategory.ORDERS,
        "order-status",
        status=labels.get(status, "updated"),
    )


def _message(
    key: str,
    locale: str | None,
    url: str,
    category: NotificationCategory,
    tag: str,
    **params: object,
) -> NotificationMessage:
    table = _RU if language_of(locale) == "ru" else _EN
    return NotificationMessage(
        title=table[key]["title"],
        body=table[key]["body"].format(**params),
        url=url,
        category=category,
        tag=tag,
    ).checked
