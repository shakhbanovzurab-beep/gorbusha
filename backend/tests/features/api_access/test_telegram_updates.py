"""Parsing Telegram updates and inline keyboards into the showcase contract."""

from gorbusha.features.api_access.application.telegram_updates import bot_update, keyboard
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotDocument

UPDATE = {
    "update_id": 10,
    "message": {
        "chat": {"id": 42, "type": "private"},
        "from": {
            "id": 42,
            "username": "buyer",
            "first_name": "Иван",
            "last_name": "Петров",
            "language_code": "ru",
        },
        "contact": {"phone_number": "+79991234567"},
    },
}
CALLBACK = {
    "update_id": 11,
    "callback_query": {
        "id": "cb-1",
        "from": {"id": 42, "first_name": "Иван"},
        "data": "catalog",
        "message": {"message_id": 7, "chat": {"id": 42, "type": "private"}},
    },
}


def test_a_message_update_carries_the_bot_username_and_contact_phone() -> None:
    parsed = bot_update(UPDATE, "shop_bot")

    assert parsed is not None
    assert parsed.bot_username == "shop_bot"
    assert parsed.chat_id == 42
    assert parsed.user.username == "buyer"
    assert parsed.user.last_name == "Петров"
    assert parsed.phone == "+79991234567"
    assert parsed.text is None
    assert parsed.document is None


def test_a_document_update_carries_the_file_metadata() -> None:
    document = {
        "update_id": 12,
        "message": {
            "chat": {"id": 42, "type": "private"},
            "from": {"id": 42, "first_name": "Иван"},
            "document": {
                "file_id": "file-1",
                "file_name": "order.xlsx",
                "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "file_size": 1234,
            },
        },
    }
    parsed = bot_update(document, "shop_bot")

    assert parsed is not None
    assert parsed.text is None
    assert parsed.document == BotDocument(
        "file-1",
        "order.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        1234,
    )


def test_a_callback_update_carries_the_bot_username_and_keyboard_requests_contact() -> None:
    parsed = bot_update(CALLBACK, "shop_bot")

    assert parsed is not None
    assert parsed.bot_username == "shop_bot"
    assert parsed.callback_id == "cb-1"
    assert parsed.callback_data == "catalog"
    assert parsed.message_id == 7
    rows = keyboard(
        (
            (BotButton("📱 Поделиться номером", request_contact=True),),
            (BotButton("В корзину", data="add:p1"),),
        )
    )
    assert rows[0][0] == {"text": "📱 Поделиться номером", "request_contact": True}
    assert rows[1][0] == {"text": "В корзину", "callback_data": "add:p1"}
