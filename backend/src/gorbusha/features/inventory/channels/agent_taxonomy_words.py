"""How building a category tree from rules reads on Leo's card, in the 16 languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import PreviewField, PreviewWording

TITLES: Final = {
    "en": "Build category tree: {categories} categories, {goods} goods",
    "ru": "Построить дерево категорий: {categories} категорий, {goods} товаров",
    "de": "Kategoriebaum bauen: {categories} Kategorien, {goods} Waren",
    "fr": "Construire l’arborescence : {categories} catégories, {goods} produits",
    "es": "Crear árbol de categorías: {categories} categorías, {goods} productos",
    "it": "Crea albero categorie: {categories} categorie, {goods} prodotti",
    "pt-BR": "Criar árvore de categorias: {categories} categorias, {goods} produtos",
    "nl": "Categorieboom bouwen: {categories} categorieën, {goods} producten",
    "tr": "Kategori ağacı oluştur: {categories} kategori, {goods} ürün",
    "ar": "بناء شجرة الفئات: {categories} فئات، {goods} منتجات",
    "hi": "श्रेणी वृक्ष बनाएँ: {categories} श्रेणियाँ, {goods} उत्पाद",
    "id": "Buat pohon kategori: {categories} kategori, {goods} produk",
    "ja": "カテゴリツリーを作成: {categories} カテゴリ、{goods} 商品",
    "ko": "카테고리 트리 만들기: {categories}개 카테고리, {goods}개 상품",
    "vi": "Tạo cây danh mục: {categories} danh mục, {goods} sản phẩm",
    "zh-Hant": "建立分類樹：{categories} 個分類、{goods} 件商品",
}  # fmt: skip
CATEGORIES: Final = {
    "en": "Categories", "ru": "Категории", "de": "Kategorien", "fr": "Catégories",
    "es": "Categorías", "it": "Categorie", "pt-BR": "Categorias", "nl": "Categorieën",
    "tr": "Kategoriler", "ar": "الفئات", "hi": "श्रेणियाँ", "id": "Kategori",
    "ja": "カテゴリ", "ko": "카테고리", "vi": "Danh mục", "zh-Hant": "分類",
}  # fmt: skip
GOODS: Final = {
    "en": "Goods", "ru": "Товары", "de": "Waren", "fr": "Produits", "es": "Productos",
    "it": "Prodotti", "pt-BR": "Produtos", "nl": "Producten", "tr": "Ürünler", "ar": "المنتجات",
    "hi": "उत्पाद", "id": "Produk", "ja": "商品", "ko": "상품", "vi": "Hàng hóa",
    "zh-Hant": "商品",
}  # fmt: skip

TAXONOMY_WORDING: Final = PreviewWording(
    key="agent.inventory.taxonomy",
    params=("categories", "goods"),
    title=TITLES,
    fields=(PreviewField("categories", CATEGORIES), PreviewField("goods", GOODS)),
)
