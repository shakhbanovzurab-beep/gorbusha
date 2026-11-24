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
