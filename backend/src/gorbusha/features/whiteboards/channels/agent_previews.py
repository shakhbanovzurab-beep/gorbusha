"""The card words of Leo's whiteboard write, in the 16 platform languages (agent 9b)."""

from typing import Final

from gorbusha.core.agent_tools.previews import Localized, PreviewField, PreviewWording

NODES: Final[Localized] = {
    "en": "Boxes", "fr": "Blocs", "de": "Blöcke", "ru": "Блоки", "nl": "Blokken",
    "it": "Blocchi", "es": "Bloques", "pt-BR": "Blocos", "ar": "المربعات", "tr": "Kutular",
    "ko": "블록", "hi": "ब्लॉक", "vi": "Khối", "zh-Hant": "區塊", "ja": "ブロック", "id": "Kotak",
}  # fmt: skip
EDGES: Final[Localized] = {
    "en": "Links", "fr": "Liens", "de": "Verbindungen", "ru": "Связи",
    "nl": "Verbindingen", "it": "Collegamenti", "es": "Enlaces", "pt-BR": "Ligações",
    "ar": "الروابط", "tr": "Bağlantılar", "ko": "연결", "hi": "कड़ियाँ",
    "vi": "Liên kết", "zh-Hant": "連線", "ja": "接続", "id": "Tautan",
}  # fmt: skip

DRAW: Final = PreviewWording(
    key="agent.whiteboards.draw",
    params=("name", "nodes", "edges"),
    title={
        "en": "Draw a diagram on “{name}”",
        "fr": "Dessiner un schéma sur « {name} »",
        "de": "Ein Diagramm auf „{name}“ zeichnen",
        "ru": "Нарисовать схему на доске «{name}»",
        "nl": "Een diagram op ‘{name}’ tekenen",
        "it": "Disegna uno schema su «{name}»",
        "es": "Dibujar un esquema en «{name}»",
        "pt-BR": "Desenhar um diagrama em “{name}”",
        "ar": "رسم مخطط على «{name}»",
        "tr": "“{name}” üzerine bir şema çiz",
        "ko": "“{name}”에 다이어그램 그리기",
        "hi": "“{name}” पर आरेख बनाएँ",
        "vi": "Vẽ sơ đồ trên “{name}”",
        "zh-Hant": "在「{name}」上繪製圖表",
        "ja": "「{name}」に図を描く",
        "id": "Gambar diagram di “{name}”",
    },
    fields=(PreviewField("nodes", NODES), PreviewField("edges", EDGES)),
)


CHANGE_ACTION: Final = {
    "rename": {
        "en": "Rename", "ru": "Переименовать", "de": "Umbenennen", "fr": "Renommer",
        "es": "Renombrar", "it": "Rinomina", "pt-BR": "Renomear", "nl": "Hernoemen",
        "tr": "Yeniden adlandır", "ar": "إعادة تسمية", "hi": "नाम बदलें", "id": "Ganti nama",
        "ja": "名前を変更", "ko": "이름 바꾸기", "vi": "Đổi tên", "zh-Hant": "重新命名",
    },
    "delete": {
        "en": "Delete", "ru": "Удалить", "de": "Löschen", "fr": "Supprimer",
        "es": "Eliminar", "it": "Elimina", "pt-BR": "Excluir", "nl": "Verwijderen",
        "tr": "Sil", "ar": "حذف", "hi": "हटाएँ", "id": "Hapus", "ja": "削除",
        "ko": "삭제", "vi": "Xóa", "zh-Hant": "刪除",
    },
}  # fmt: skip

CHANGE: Final = PreviewWording(
    key="agent.whiteboards.change",
    params=("action", "name", "title"),
    title={
        "en": "{action} the board “{name}”", "ru": "{action} доску «{name}»",
        "de": "{action} „{name}“", "fr": "{action} le tableau « {name} »",
        "es": "{action} el tablero «{name}»", "it": "{action} la bacheca «{name}»",
        "pt-BR": "{action} o quadro “{name}”", "nl": "{action} het bord ‘{name}’",
        "tr": "“{name}” panosunu {action}", "ar": "{action} لوحة «{name}»",
        "hi": "बोर्ड “{name}” को {action}", "id": "{action} papan “{name}”",
        "ja": "ボード「{name}」を{action}", "ko": "보드 “{name}” {action}",
        "vi": "{action} bảng “{name}”", "zh-Hant": "{action}看板「{name}」",
    },
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, CHANGE_ACTION),
        PreviewField("title", {
            "en": "New title", "ru": "Новое название", "de": "Neuer Titel",
            "fr": "Nouveau titre", "es": "Nuevo título", "it": "Nuovo titolo",
            "pt-BR": "Novo título", "nl": "Nieuwe titel", "tr": "Yeni başlık",
            "ar": "العنوان الجديد", "hi": "नया शीर्षक", "id": "Judul baru",
            "ja": "新しいタイトル", "ko": "새 제목", "vi": "Tiêu đề mới",
            "zh-Hant": "新標題",
        }),
    ),
)  # fmt: skip


ELEMENT_ACTION: Final = {
    "edit": {
        "en": "Change", "ru": "Изменить", "de": "Ändern", "fr": "Modifier", "es": "Cambiar",
        "it": "Modifica", "pt-BR": "Alterar", "nl": "Wijzigen", "tr": "Değiştir",
        "ar": "تعديل", "hi": "बदलें", "id": "Ubah", "ja": "編集", "ko": "수정",
        "vi": "Sửa", "zh-Hant": "修改",
    },
    "delete": {
        "en": "Delete", "ru": "Удалить", "de": "Löschen", "fr": "Supprimer", "es": "Eliminar",
        "it": "Elimina", "pt-BR": "Excluir", "nl": "Verwijderen", "tr": "Sil", "ar": "حذف",
        "hi": "हटाएँ", "id": "Hapus", "ja": "削除", "ko": "삭제", "vi": "Xóa", "zh-Hant": "刪除",
    },
}  # fmt: skip

ELEMENT: Final = PreviewWording(
    key="agent.whiteboards.element",
    params=("action", "name", "text"),
    title={
        "en": "{action} an element of “{name}”", "ru": "{action} элемент доски «{name}»",
        "de": "{action} ein Element von „{name}“", "fr": "{action} un élément de « {name} »",
        "es": "{action} un elemento de «{name}»", "it": "{action} un elemento di «{name}»",
        "pt-BR": "{action} um elemento de “{name}”", "nl": "{action} een element van ‘{name}’",
        "tr": "“{name}” öğesinin bir öğesini {action}", "ar": "{action} عنصرًا في «{name}»",
        "hi": "“{name}” का एक तत्व {action}", "id": "{action} elemen “{name}”",
        "ja": "「{name}」の要素を{action}", "ko": "“{name}”의 요소 {action}",
        "vi": "{action} một phần tử của “{name}”", "zh-Hant": "{action}「{name}」的元素",
    },
    fields=(
        PreviewField("action", {
            "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
            "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
            "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
            "zh-Hant": "動作",
        }, ELEMENT_ACTION),
        PreviewField("text", {
            "en": "Text", "ru": "Текст", "de": "Text", "fr": "Texte", "es": "Texto",
            "it": "Testo", "pt-BR": "Texto", "nl": "Tekst", "tr": "Metin", "ar": "النص",
            "hi": "पाठ", "id": "Teks", "ja": "テキスト", "ko": "텍스트", "vi": "Văn bản",
            "zh-Hant": "文字",
        }),
    ),
)  # fmt: skip
