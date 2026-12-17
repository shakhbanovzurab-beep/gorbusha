"""How a bulk removal of store categories reads on its card, in the 16 languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import Localized, PreviewField, PreviewWording
from gorbusha.features.inventory.channels.agent_category_words import GOODS

CATEGORIES: Final[Localized] = {
    "en": "Categories", "ru": "Категории", "de": "Kategorien", "fr": "Catégories",
    "es": "Categorías", "it": "Categorie", "pt-BR": "Categorias", "nl": "Categorieën",
    "tr": "Kategoriler", "ar": "الفئات", "hi": "श्रेणियाँ", "id": "Kategori",
    "ja": "カテゴリ", "ko": "카테고리", "vi": "Danh mục", "zh-Hant": "分類",
}  # fmt: skip
TITLES: Final[Localized] = {
    "en": "Delete {count} categories",
    "ru": "Удалить категории: {count}",
    "de": "Kategorien löschen: {count}",
    "fr": "Supprimer les catégories : {count}",
    "es": "Eliminar categorías: {count}",
    "it": "Elimina categorie: {count}",
    "pt-BR": "Excluir categorias: {count}",
    "nl": "Categorieën verwijderen: {count}",
    "tr": "Kategorileri sil: {count}",
    "ar": "حذف الفئات: {count}",
    "hi": "श्रेणियाँ हटाएँ: {count}",
    "id": "Hapus kategori: {count}",
    "ja": "カテゴリを削除: {count}",
    "ko": "카테고리 삭제: {count}",
    "vi": "Xóa danh mục: {count}",
    "zh-Hant": "刪除分類：{count}",
}  # fmt: skip

DELETE_CATEGORIES_WORDING: Final = PreviewWording(
    key="agent.inventory.categories_delete",
    params=("count", "goods", "names"),
    title=TITLES,
    fields=(
        PreviewField("count", CATEGORIES),
        PreviewField("goods", GOODS),
    ),
    body="names",
)
