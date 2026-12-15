"""How Leo's product edits read on their card, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

EDIT_WORDING: Final = PreviewWording(
    key="agent.catalog.edit_products",
    params=("count", "lines"),
    title={
        "en": "Change products", "ru": "Изменить товары", "de": "Produkte ändern",
        "fr": "Modifier des produits", "es": "Cambiar productos", "it": "Modifica prodotti",
        "pt-BR": "Alterar produtos", "nl": "Producten wijzigen", "tr": "Ürünleri değiştir",
        "ar": "تعديل المنتجات", "hi": "उत्पाद बदलें", "id": "Ubah produk",
        "ja": "商品を変更", "ko": "상품 변경", "vi": "Sửa sản phẩm", "zh-Hant": "修改商品",
    },
    fields=(
        PreviewField("count", {
            "en": "Products", "ru": "Товаров", "de": "Produkte", "fr": "Produits",
            "es": "Productos", "it": "Prodotti", "pt-BR": "Produtos", "nl": "Producten",
            "tr": "Ürün", "ar": "المنتجات", "hi": "उत्पाद", "id": "Produk", "ja": "商品数",
            "ko": "상품", "vi": "Sản phẩm", "zh-Hant": "商品",
        }),
    ),
    body="lines",
)  # fmt: skip
