"""How Leo's messenger write cards read, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

ACTION: Final = {
    "send": {
        "en": "Send the message", "ru": "Отправить сообщение", "de": "Nachricht senden",
        "fr": "Envoyer le message", "es": "Enviar el mensaje", "it": "Invia il messaggio",
        "pt-BR": "Enviar a mensagem", "nl": "Bericht versturen", "tr": "Mesajı gönder",
        "ar": "إرسال الرسالة", "hi": "संदेश भेजें", "id": "Kirim pesan", "ja": "メッセージを送信",
        "ko": "메시지 보내기", "vi": "Gửi tin nhắn", "zh-Hant": "傳送訊息",
    },
    "edit": {
        "en": "Change the message", "ru": "Изменить сообщение", "de": "Nachricht ändern",
        "fr": "Modifier le message", "es": "Editar el mensaje", "it": "Modifica il messaggio",
        "pt-BR": "Editar a mensagem", "nl": "Bericht wijzigen", "tr": "Mesajı değiştir",
        "ar": "تعديل الرسالة", "hi": "संदेश बदलें", "id": "Ubah pesan", "ja": "メッセージを編集",
        "ko": "메시지 수정", "vi": "Sửa tin nhắn", "zh-Hant": "修改訊息",
    },
    "delete": {
        "en": "Delete the messages", "ru": "Удалить сообщения", "de": "Nachrichten löschen",
        "fr": "Supprimer les messages", "es": "Eliminar los mensajes", "it": "Elimina i messaggi",
        "pt-BR": "Excluir as mensagens", "nl": "Berichten verwijderen", "tr": "Mesajları sil",
        "ar": "حذف الرسائل", "hi": "संदेश हटाएँ", "id": "Hapus pesan", "ja": "メッセージを削除",
        "ko": "메시지 삭제", "vi": "Xóa tin nhắn", "zh-Hant": "刪除訊息",
    },
}  # fmt: skip

MESSAGE: Final = PreviewWording(
    key="agent.messages.message",
    params=("action", "conversation", "count", "text"),
    title={code: "{action}" for code in ACTION["send"]},
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, ACTION),
        PreviewField("conversation", {
            "en": "Conversation", "ru": "Диалог", "de": "Unterhaltung", "fr": "Conversation",
            "es": "Conversación", "it": "Conversazione", "pt-BR": "Conversa", "nl": "Gesprek",
            "tr": "Sohbet", "ar": "المحادثة", "hi": "बातचीत", "id": "Percakapan",
            "ja": "会話", "ko": "대화", "vi": "Cuộc trò chuyện", "zh-Hant": "對話",
        }),
        PreviewField("count", {
            "en": "Messages", "ru": "Сообщений", "de": "Nachrichten", "fr": "Messages",
            "es": "Mensajes", "it": "Messaggi", "pt-BR": "Mensagens", "nl": "Berichten",
            "tr": "Mesaj", "ar": "الرسائل", "hi": "संदेश", "id": "Pesan", "ja": "件数",
            "ko": "메시지", "vi": "Tin nhắn", "zh-Hant": "訊息",
        }),
    ),
    body="text",
)  # fmt: skip
