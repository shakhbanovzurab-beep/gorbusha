"""How Leo's mail write cards read, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

ACTION: Final = {
    "send": {
        "en": "Send the email", "ru": "Отправить письмо", "de": "E-Mail senden",
        "fr": "Envoyer l’e-mail", "es": "Enviar el correo", "it": "Invia l’e-mail",
        "pt-BR": "Enviar o e-mail", "nl": "E-mail versturen", "tr": "E-postayı gönder",
        "ar": "إرسال البريد", "hi": "ईमेल भेजें", "id": "Kirim email", "ja": "メールを送信",
        "ko": "이메일 보내기", "vi": "Gửi email", "zh-Hant": "傳送電子郵件",
    },
    "move": {
        "en": "Move the email", "ru": "Переместить письмо", "de": "E-Mail verschieben",
        "fr": "Déplacer l’e-mail", "es": "Mover el correo", "it": "Sposta l’e-mail",
        "pt-BR": "Mover o e-mail", "nl": "E-mail verplaatsen", "tr": "E-postayı taşı",
        "ar": "نقل البريد", "hi": "ईमेल ले जाएँ", "id": "Pindahkan email", "ja": "メールを移動",
        "ko": "이메일 이동", "vi": "Chuyển email", "zh-Hant": "移動電子郵件",
    },
    "flag": {
        "en": "Change the email's flags", "ru": "Изменить флаги письма",
        "de": "Flags der E-Mail ändern", "fr": "Modifier les indicateurs de l’e-mail",
        "es": "Cambiar las marcas del correo", "it": "Cambia i contrassegni dell’e-mail",
        "pt-BR": "Alterar os sinalizadores do e-mail", "nl": "E-mailmarkeringen wijzigen",
        "tr": "E-posta işaretlerini değiştir", "ar": "تعديل علامات البريد",
        "hi": "ईमेल के फ़्लैग बदलें", "id": "Ubah tanda email",
        "ja": "メールのフラグを変更", "ko": "이메일 플래그 변경",
        "vi": "Đổi cờ email", "zh-Hant": "修改電子郵件標記",
    },
    "delete": {
        "en": "Delete the email", "ru": "Удалить письмо", "de": "E-Mail löschen",
        "fr": "Supprimer l’e-mail", "es": "Eliminar el correo", "it": "Elimina l’e-mail",
        "pt-BR": "Excluir o e-mail", "nl": "E-mail verwijderen", "tr": "E-postayı sil",
        "ar": "حذف البريد", "hi": "ईमेल हटाएँ", "id": "Hapus email", "ja": "メールを削除",
        "ko": "이메일 삭제", "vi": "Xóa email", "zh-Hant": "刪除電子郵件",
    },
}  # fmt: skip

MESSAGE: Final = PreviewWording(
    key="agent.mail.message",
    params=("action", "subject", "to", "text"),
    title={code: "{action}" for code in ACTION["send"]},
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, ACTION),
        PreviewField("subject", {
            "en": "Subject", "ru": "Тема", "de": "Betreff", "fr": "Objet", "es": "Asunto",
            "it": "Oggetto", "pt-BR": "Assunto", "nl": "Onderwerp", "tr": "Konu",
            "ar": "الموضوع", "hi": "विषय", "id": "Subjek", "ja": "件名", "ko": "제목",
            "vi": "Chủ đề", "zh-Hant": "主旨",
        }),
        PreviewField("to", {
            "en": "To", "ru": "Кому", "de": "An", "fr": "À", "es": "Para", "it": "A",
            "pt-BR": "Para", "nl": "Aan", "tr": "Kime", "ar": "إلى", "hi": "प्रति",
            "id": "Kepada", "ja": "宛先", "ko": "받는 사람", "vi": "Đến", "zh-Hant": "收件人",
        }),
    ),
    body="text",
)  # fmt: skip
