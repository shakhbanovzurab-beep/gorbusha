"""Parsing Telegram updates and inline keyboards into the showcase contract."""

from typing import Any

from gorbusha.features.shop_bot.contracts.bot import (
    BotDocument,
    BotKeyboard,
    BotUpdate,
    BotUser,
)


def bot_update(update: dict[str, Any], bot_username: str | None = None) -> BotUpdate | None:
    update_id = update.get("update_id")
    if not isinstance(update_id, int):
        return None
    callback = update.get("callback_query")
    if isinstance(callback, dict):
        message = _dict(callback.get("message"))
        chat = _dict(message.get("chat"))
        user = _dict(callback.get("from"))
        if not isinstance(chat.get("id"), int) or not isinstance(user.get("id"), int):
            return None
        data = callback.get("data")
        return BotUpdate(
            update_id=update_id,
            chat_id=chat["id"],
            chat_type=str(chat.get("type", "")),
            user=_user(user),
            callback_id=str(callback.get("id", "")),
            callback_data=data if isinstance(data, str) else None,
            message_id=message.get("message_id")
            if isinstance(message.get("message_id"), int)
            else None,
            bot_username=bot_username,
        )
    incoming = update.get("message")
    if not isinstance(incoming, dict):
        return None
    chat = _dict(incoming.get("chat"))
    user = _dict(incoming.get("from"))
    contact = _dict(incoming.get("contact"))
    if not isinstance(chat.get("id"), int):
        return None
    if not isinstance(user.get("id"), int):
        user = {"id": chat["id"]}
    text = incoming.get("text")
    phone = contact.get("phone_number")
    document = _document(_dict(incoming.get("document")))
    return BotUpdate(
        update_id=update_id,
        chat_id=chat["id"],
        chat_type=str(chat.get("type", "")),
        user=_user(user),
        text=text if isinstance(text, str) else None,
        phone=phone if isinstance(phone, str) else None,
        bot_username=bot_username,
        document=document,
    )


def _document(value: dict[str, Any]) -> BotDocument | None:
    file_id = value.get("file_id")
    if not isinstance(file_id, str) or not file_id:
        return None
    file_name = value.get("file_name")
    mime_type = value.get("mime_type")
    file_size = value.get("file_size")
    return BotDocument(
        file_id=file_id,
        file_name=file_name if isinstance(file_name, str) else None,
        mime_type=mime_type if isinstance(mime_type, str) else None,
        file_size=file_size if isinstance(file_size, int) else None,
    )


def _dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _user(value: dict[str, Any]) -> BotUser:
    username = value.get("username")
    last_name = value.get("last_name")
    first_name = value.get("first_name")
    language = value.get("language_code")
    return BotUser(
        id=int(value["id"]),
        username=username if isinstance(username, str) else None,
        first_name=first_name if isinstance(first_name, str) else "",
        last_name=last_name if isinstance(last_name, str) else None,
        language_code=language if isinstance(language, str) else None,
    )


def keyboard(keyboard: BotKeyboard) -> list[list[dict[str, Any]]]:
    rows: list[list[dict[str, Any]]] = []
    for row in keyboard:
        buttons: list[dict[str, Any]] = []
        for button in row:
            value: dict[str, Any] = {"text": button.text[:64]}
            if button.data is not None:
                value["callback_data"] = button.data[:64]
            if button.url is not None:
                value["url"] = button.url
            if button.request_contact:
                value["request_contact"] = True
            buttons.append(value)
        if buttons:
            rows.append(buttons)
    return rows
