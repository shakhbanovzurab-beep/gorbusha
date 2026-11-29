"""How Leo's calendar write cards read, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

ACTION: Final = {
    "create": {
        "en": "Create", "ru": "Создать", "de": "Erstellen", "fr": "Créer", "es": "Crear",
        "it": "Crea", "pt-BR": "Criar", "nl": "Aanmaken", "tr": "Oluştur", "ar": "إنشاء",
        "hi": "बनाएँ", "id": "Buat", "ja": "作成", "ko": "만들기", "vi": "Tạo", "zh-Hant": "建立",
    },
    "update": {
        "en": "Change", "ru": "Изменить", "de": "Ändern", "fr": "Modifier", "es": "Editar",
        "it": "Modifica", "pt-BR": "Editar", "nl": "Bijwerken", "tr": "Güncelle", "ar": "تعديل",
        "hi": "बदलें", "id": "Ubah", "ja": "編集", "ko": "수정", "vi": "Sửa", "zh-Hant": "修改",
    },
    "delete": {
        "en": "Delete", "ru": "Удалить", "de": "Löschen", "fr": "Supprimer", "es": "Eliminar",
        "it": "Elimina", "pt-BR": "Excluir", "nl": "Verwijderen", "tr": "Sil", "ar": "حذف",
        "hi": "हटाएँ", "id": "Hapus", "ja": "削除", "ko": "삭제", "vi": "Xóa", "zh-Hant": "刪除",
    },
}  # fmt: skip

EVENT: Final = PreviewWording(
    key="agent.calendar.event",
    params=("action", "title", "when"),
    title={
        "en": "{action}: {title}", "ru": "{action}: {title}", "de": "{action}: {title}",
        "fr": "{action} : {title}", "es": "{action}: {title}", "it": "{action}: {title}",
        "pt-BR": "{action}: {title}", "nl": "{action}: {title}", "tr": "{action}: {title}",
        "ar": "{action}: {title}", "hi": "{action}: {title}", "id": "{action}: {title}",
        "ja": "{action}: {title}", "ko": "{action}: {title}", "vi": "{action}: {title}",
        "zh-Hant": "{action}：{title}",
    },
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, ACTION),
        PreviewField("title", {
            "en": "Event", "ru": "Событие", "de": "Termin", "fr": "Événement", "es": "Evento",
            "it": "Evento", "pt-BR": "Evento", "nl": "Afspraak", "tr": "Etkinlik",
            "ar": "الحدث", "hi": "इवेंट", "id": "Acara", "ja": "予定", "ko": "일정",
            "vi": "Sự kiện", "zh-Hant": "事件",
        }),
        PreviewField("when", {
            "en": "When", "ru": "Когда", "de": "Wann", "fr": "Quand", "es": "Cuándo",
            "it": "Quando", "pt-BR": "Quando", "nl": "Wanneer", "tr": "Ne zaman", "ar": "متى",
            "hi": "कब", "id": "Kapan", "ja": "いつ", "ko": "언제", "vi": "Khi nào",
            "zh-Hant": "時間",
        }),
    ),
)  # fmt: skip
