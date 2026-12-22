"""Notification wording in the person's language, with English as the fallback."""

from dataclasses import dataclass, replace
from typing import Final, Literal
from uuid import UUID

from gorbusha.core.i18n.locales import LOCALE_BY_CODE
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.message import (
    MAX_TITLE_LENGTH,
    NotificationMessage,
)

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
    "call": {
        "audio": "Incoming call",
        "video": "Incoming video call",
        "missed_audio": "Missed call",
        "missed_video": "Missed video call",
        "over": "The call is over",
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
    "call": {
        "audio": "Входящий звонок",
        "video": "Входящий видеозвонок",
        "missed_audio": "Пропущенный звонок",
        "missed_video": "Пропущенный видеозвонок",
        "over": "Звонок завершён",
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


@dataclass(frozen=True, slots=True)
class CallNotice:
    """What a call's push says."""

    call_id: UUID
    conversation_id: UUID
    caller_name: str
    media: Literal["audio", "video"]
    phase: Literal["ringing", "missed", "over"]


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


def message_received(
    locale: str | None, panel: str, conversation_id: UUID | None = None, sender: str = ""
) -> NotificationMessage:
    """A new messenger message, titled with its sender and opening its conversation.

    The text itself stays out: message bodies are encrypted at rest and this table is not.
    """
    url, tag = _messages_url(panel), "message"
    if conversation_id is not None:
        url, tag = f"{url}?chat={conversation_id}", f"message:{conversation_id}"
    plain = _message("message", locale, url, NotificationCategory.MESSAGES, tag)
    return replace(plain, title=sender[:MAX_TITLE_LENGTH]).checked if sender.strip() else plain


def call_message(locale: str | None, panel: str, call: CallNotice) -> NotificationMessage:
    """A call that rings, was missed or is over: the caller's name and what happened."""
    words = (_RU if language_of(locale) == "ru" else _EN)["call"]
    key = {"ringing": call.media, "missed": f"missed_{call.media}"}.get(call.phase, "over")
    url = f"{_messages_url(panel)}?chat={call.conversation_id}"
    if call.phase == "ringing":
        url = f"{url}&call={call.call_id}"
    return NotificationMessage(
        title=call.caller_name[:MAX_TITLE_LENGTH].strip() or "Gorbusha",
        body=words[key],
        url=url,
        category=NotificationCategory.CALLS,
        tag=f"call:{call.call_id}:{call.phase}",
    ).checked


def _messages_url(panel: str) -> str:
    return "/store/messages" if panel == "store" else "/app/messages"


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
