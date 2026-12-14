"""How Leo's catalogue row change reads on its card, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

ROWS_WORDING: Final = PreviewWording(
    key="agent.catalog.rows",
    params=("rows", "sql"),
    title={
        "en": "Change catalogue rows", "ru": "Изменить строки каталога",
        "de": "Katalogzeilen ändern", "fr": "Modifier des lignes du catalogue",
        "es": "Cambiar filas del catálogo", "it": "Modifica righe del catalogo",
        "pt-BR": "Alterar linhas do catálogo", "nl": "Catalogusregels wijzigen",
        "tr": "Katalog satırlarını değiştir", "ar": "تعديل صفوف الكتالوج",
        "hi": "कैटलॉग की पंक्तियाँ बदलें", "id": "Ubah baris katalog",
        "ja": "カタログの行を変更", "ko": "카탈로그 행 변경",
        "vi": "Sửa các dòng trong danh mục", "zh-Hant": "修改目錄資料列",
    },
    fields=(
        PreviewField("rows", {
            "en": "Rows", "ru": "Строк", "de": "Zeilen", "fr": "Lignes", "es": "Filas",
            "it": "Righe", "pt-BR": "Linhas", "nl": "Regels", "tr": "Satır", "ar": "الصفوف",
            "hi": "पंक्तियाँ", "id": "Baris", "ja": "行数", "ko": "행", "vi": "Số dòng",
            "zh-Hant": "資料列",
        }),
    ),
    body="sql",
)  # fmt: skip
