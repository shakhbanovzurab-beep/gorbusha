"""How a bulk removal of store categories reads on its card, in the 16 languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import Localized, PreviewField, PreviewWording
from gorbusha.features.inventory.channels.agent_category_words import UNCATEGORIZED_GOODS

CATEGORIES: Final[Localized] = {
    "en": "Categories", "ru": "Категории", "de": "Kategorien", "fr": "Catégories",
    "es": "Categorías", "it": "Categorie", "pt-BR": "Categorias", "nl": "Categorieën",
    "tr": "Kategoriler", "ar": "الفئات", "hi": "श्रेणियाँ", "id": "Kategori",
    "ja": "カテゴリ", "ko": "카테고리", "vi": "Danh mục", "zh-Hant": "分類",
}  # fmt: skip
TITLES: Final[Localized] = {
    "en": "Delete {count} categories and all their subcategories",
    "ru": "Удалить категории: {count} и все их подкатегории",
    "de": "Kategorien löschen: {count} und alle Unterkategorien",
    "fr": "Supprimer les catégories : {count} et toutes leurs sous-catégories",
    "es": "Eliminar categorías: {count} y todas sus subcategorías",
    "it": "Elimina categorie: {count} e tutte le loro sottocategorie",
    "pt-BR": "Excluir categorias: {count} e todas as suas subcategorias",
    "nl": "Categorieën verwijderen: {count} en al hun subcategorieën",
    "tr": "Kategorileri sil: {count} ve tüm alt kategorilerini",
    "ar": "حذف الفئات: {count} وجميع فئاتها الفرعية",
    "hi": "श्रेणियाँ हटाएँ: {count} और उनकी सभी उपश्रेणियाँ",
    "id": "Hapus kategori: {count} dan semua subkategorinya",
    "ja": "カテゴリを削除: {count} とすべてのサブカテゴリ",
    "ko": "카테고리 삭제: {count} 및 모든 하위 카테고리",
    "vi": "Xóa danh mục: {count} và tất cả danh mục con",
    "zh-Hant": "刪除分類：{count} 及其所有子分類",
}  # fmt: skip

DELETE_CATEGORIES_WORDING: Final = PreviewWording(
    key="agent.inventory.categories_delete",
    params=("count", "goods", "names"),
    title=TITLES,
    fields=(
        PreviewField("count", CATEGORIES),
        PreviewField("goods", UNCATEGORIZED_GOODS),
    ),
    body="names",
)
