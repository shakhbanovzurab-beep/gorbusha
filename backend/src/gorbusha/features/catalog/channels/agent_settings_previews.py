"""How Leo's catalogue-settings card reads, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

ACTION: Final = {
    "markup_create": {
        "en": "Add a markup rule", "ru": "Добавить правило наценки",
        "de": "Aufschlagsregel hinzufügen", "fr": "Ajouter une règle de majoration",
        "es": "Añadir una regla de margen", "it": "Aggiungi una regola di ricarico",
        "pt-BR": "Adicionar uma regra de margem", "nl": "Een opslagregel toevoegen",
        "tr": "Kâr marjı kuralı ekle", "ar": "إضافة قاعدة هامش",
        "hi": "मार्कअप नियम जोड़ें", "id": "Tambah aturan markup",
        "ja": "値上げルールを追加", "ko": "마크업 규칙 추가",
        "vi": "Thêm quy tắc chênh lệch giá", "zh-Hant": "新增加價規則",
    },
    "markup_update": {
        "en": "Change a markup rule", "ru": "Изменить правило наценки",
        "de": "Aufschlagsregel ändern", "fr": "Modifier une règle de majoration",
        "es": "Cambiar una regla de margen", "it": "Modifica una regola di ricarico",
        "pt-BR": "Alterar uma regra de margem", "nl": "Een opslagregel wijzigen",
        "tr": "Kâr marjı kuralını değiştir", "ar": "تعديل قاعدة هامش",
        "hi": "मार्कअप नियम बदलें", "id": "Ubah aturan markup",
        "ja": "値上げルールを変更", "ko": "마크업 규칙 변경",
        "vi": "Sửa quy tắc chênh lệch giá", "zh-Hant": "修改加價規則",
    },
    "markup_toggle": {
        "en": "Switch a markup rule", "ru": "Включить или выключить правило наценки",
        "de": "Aufschlagsregel umschalten", "fr": "Activer ou désactiver une règle de majoration",
        "es": "Activar o desactivar una regla de margen",
        "it": "Attiva o disattiva una regola di ricarico",
        "pt-BR": "Ativar ou desativar uma regra de margem",
        "nl": "Een opslagregel aan- of uitzetten", "tr": "Kâr marjı kuralını aç/kapat",
        "ar": "تشغيل أو إيقاف قاعدة هامش", "hi": "मार्कअप नियम चालू/बंद करें",
        "id": "Aktifkan/nonaktifkan aturan markup", "ja": "値上げルールを切り替え",
        "ko": "마크업 규칙 켜기/끄기", "vi": "Bật/tắt quy tắc chênh lệch giá",
        "zh-Hant": "切換加價規則",
    },
    "markup_delete": {
        "en": "Delete a markup rule", "ru": "Удалить правило наценки",
        "de": "Aufschlagsregel löschen", "fr": "Supprimer une règle de majoration",
        "es": "Eliminar una regla de margen", "it": "Elimina una regola di ricarico",
        "pt-BR": "Excluir uma regra de margem", "nl": "Een opslagregel verwijderen",
        "tr": "Kâr marjı kuralını sil", "ar": "حذف قاعدة هامش",
        "hi": "मार्कअप नियम हटाएँ", "id": "Hapus aturan markup",
        "ja": "値上げルールを削除", "ko": "마크업 규칙 삭제",
        "vi": "Xóa quy tắc chênh lệch giá", "zh-Hant": "刪除加價規則",
    },
    "automation": {
        "en": "Change the catalogue automation", "ru": "Изменить автоматизацию каталога",
        "de": "Katalog-Automatisierung ändern", "fr": "Modifier l’automatisation du catalogue",
        "es": "Cambiar la automatización del catálogo",
        "it": "Cambia l’automazione del catalogo",
        "pt-BR": "Alterar a automação do catálogo", "nl": "Catalogusautomatisering wijzigen",
        "tr": "Katalog otomasyonunu değiştir", "ar": "تعديل أتمتة الكتالوج",
        "hi": "कैटलॉग ऑटोमेशन बदलें", "id": "Ubah otomatisasi katalog",
        "ja": "カタログ自動化を変更", "ko": "카탈로그 자동화 변경",
        "vi": "Sửa tự động hóa danh mục", "zh-Hant": "修改目錄自動化",
    },
}  # fmt: skip

SETTINGS: Final = PreviewWording(
    key="agent.catalog.settings",
    params=("action", "target"),
    title={code: "{action}" for code in ACTION["markup_create"]},
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, ACTION),
        PreviewField("target", {
            "en": "Target", "ru": "Область", "de": "Bereich", "fr": "Cible", "es": "Ámbito",
            "it": "Ambito", "pt-BR": "Alvo", "nl": "Doel", "tr": "Kapsam", "ar": "النطاق",
            "hi": "लक्ष्य", "id": "Sasaran", "ja": "対象", "ko": "대상", "vi": "Phạm vi",
            "zh-Hant": "範圍",
        }),
    ),
)  # fmt: skip
