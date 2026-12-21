"""How Leo's category changes read on their cards, in the 16 platform languages."""

from typing import Final

from gorbusha.core.agent_tools.previews import Localized, PreviewField, PreviewWording

ACTION: Final[Localized] = {
    "en": "Action", "ru": "Действие", "de": "Aktion", "fr": "Action", "es": "Acción",
    "it": "Azione", "pt-BR": "Ação", "nl": "Actie", "tr": "İşlem", "ar": "الإجراء",
    "hi": "क्रिया", "id": "Tindakan", "ja": "操作", "ko": "작업", "vi": "Hành động",
    "zh-Hant": "動作",
}  # fmt: skip
CATEGORY: Final[Localized] = {
    "en": "Category", "ru": "Категория", "de": "Kategorie", "fr": "Catégorie", "es": "Categoría",
    "it": "Categoria", "pt-BR": "Categoria", "nl": "Categorie", "tr": "Kategori", "ar": "الفئة",
    "hi": "श्रेणी", "id": "Kategori", "ja": "カテゴリ", "ko": "카테고리", "vi": "Danh mục",
    "zh-Hant": "分類",
}  # fmt: skip
GOODS: Final[Localized] = {
    "en": "Goods", "ru": "Товары", "de": "Waren", "fr": "Produits", "es": "Productos",
    "it": "Prodotti", "pt-BR": "Produtos", "nl": "Producten", "tr": "Ürünler", "ar": "المنتجات",
    "hi": "उत्पाद", "id": "Produk", "ja": "商品", "ko": "상품", "vi": "Hàng hóa",
    "zh-Hant": "商品",
}  # fmt: skip
UNCATEGORIZED_GOODS: Final[Localized] = {
    "en": "Goods moved to uncategorized", "ru": "Товары в «Без категории»",
    "de": "Waren nach „Ohne Kategorie“", "fr": "Produits déplacés vers « Sans catégorie »",
    "es": "Productos movidos a «Sin categoría»",
    "it": "Prodotti spostati in «Senza categoria»",
    "pt-BR": "Produtos movidos para “Sem categoria”",
    "nl": "Naar ‘Geen categorie’ verplaatste producten",
    "tr": "“Kategorisiz”e taşınan ürünler", "ar": "المنتجات المنقولة إلى «بدون فئة»",
    "hi": "“बिना श्रेणी” में ले जाए गए उत्पाद",
    "id": "Produk dipindahkan ke “Tanpa kategori”",
    "ja": "「カテゴリなし」に移動する商品", "ko": "“카테고리 없음”으로 이동되는 상품",
    "vi": "Sản phẩm chuyển sang “Không có danh mục”",
    "zh-Hant": "移至「未分類」的商品",
}  # fmt: skip
NEW_NAME: Final[Localized] = {
    "en": "New name", "ru": "Новое название", "de": "Neuer Name", "fr": "Nouveau nom",
    "es": "Nuevo nombre", "it": "Nuovo nome", "pt-BR": "Novo nome", "nl": "Nieuwe naam",
    "tr": "Yeni ad", "ar": "الاسم الجديد", "hi": "नया नाम", "id": "Nama baru",
    "ja": "新しい名前", "ko": "새 이름", "vi": "Tên mới", "zh-Hant": "新名稱",
}  # fmt: skip
DESTINATION: Final[Localized] = {
    "en": "Move to", "ru": "Куда переместить", "de": "Verschieben nach", "fr": "Déplacer vers",
    "es": "Mover a", "it": "Sposta in", "pt-BR": "Mover para", "nl": "Verplaatsen naar",
    "tr": "Şuraya taşı", "ar": "النقل إلى", "hi": "यहाँ ले जाएँ", "id": "Pindahkan ke",
    "ja": "移動先", "ko": "이동 대상", "vi": "Chuyển đến", "zh-Hant": "移至",
}  # fmt: skip
MARKUP: Final[Localized] = {
    "en": "Markup", "ru": "Наценка", "de": "Aufschlag", "fr": "Marge", "es": "Margen",
    "it": "Ricarico", "pt-BR": "Margem", "nl": "Opslag", "tr": "Kâr payı", "ar": "الهامش",
    "hi": "मार्कअप", "id": "Markup", "ja": "値入率", "ko": "마진", "vi": "Mức cộng giá",
    "zh-Hant": "加價",
}  # fmt: skip
PARENT: Final[Localized] = {
    "en": "Parent category", "ru": "Родительская категория", "de": "Übergeordnete Kategorie",
    "fr": "Catégorie parente", "es": "Categoría superior", "it": "Categoria padre",
    "pt-BR": "Categoria pai", "nl": "Bovenliggende categorie", "tr": "Üst kategori",
    "ar": "الفئة الأم", "hi": "मूल श्रेणी", "id": "Kategori induk", "ja": "親カテゴリ",
    "ko": "상위 카테고리", "vi": "Danh mục cha", "zh-Hant": "上層分類",
}  # fmt: skip
PARENT_ROOT: Final[Localized] = {
    "en": "Top level", "ru": "Верхний уровень", "de": "Oberste Ebene",
    "fr": "Niveau supérieur", "es": "Nivel superior", "it": "Livello superiore",
    "pt-BR": "Nível superior", "nl": "Bovenste niveau", "tr": "Üst düzey",
    "ar": "المستوى الأعلى", "hi": "शीर्ष स्तर", "id": "Tingkat teratas", "ja": "最上位",
    "ko": "최상위", "vi": "Cấp cao nhất", "zh-Hant": "最上層",
}  # fmt: skip
STOCK: Final[Localized] = {
    "en": "Stock", "ru": "Остаток", "de": "Bestand", "fr": "Stock", "es": "Existencias",
    "it": "Scorte", "pt-BR": "Estoque", "nl": "Voorraad", "tr": "Stok", "ar": "المخزون",
    "hi": "स्टॉक", "id": "Stok", "ja": "在庫", "ko": "재고", "vi": "Tồn kho", "zh-Hant": "庫存",
}  # fmt: skip

ACTIONS: Final[dict[str, Localized]] = {
    "create": {
        "en": "Create", "ru": "Создать", "de": "Erstellen", "fr": "Créer", "es": "Crear",
        "it": "Crea", "pt-BR": "Criar", "nl": "Aanmaken", "tr": "Oluştur", "ar": "إنشاء",
        "hi": "बनाएँ", "id": "Buat", "ja": "作成", "ko": "만들기", "vi": "Tạo",
        "zh-Hant": "建立",
    },
    "rename": {
        "en": "Rename", "ru": "Переименовать", "de": "Umbenennen", "fr": "Renommer",
        "es": "Renombrar", "it": "Rinomina", "pt-BR": "Renomear", "nl": "Hernoemen",
        "tr": "Yeniden adlandır", "ar": "إعادة تسمية", "hi": "नाम बदलें", "id": "Ganti nama",
        "ja": "名前を変更", "ko": "이름 변경", "vi": "Đổi tên", "zh-Hant": "重新命名",
    },
    "reparent": {
        "en": "Move category", "ru": "Переместить категорию", "de": "Kategorie verschieben",
        "fr": "Déplacer la catégorie", "es": "Mover categoría", "it": "Sposta categoria",
        "pt-BR": "Mover categoria", "nl": "Categorie verplaatsen", "tr": "Kategoriyi taşı",
        "ar": "نقل الفئة", "hi": "श्रेणी ले जाएँ", "id": "Pindahkan kategori",
        "ja": "カテゴリを移動", "ko": "카테고리 이동", "vi": "Chuyển danh mục",
        "zh-Hant": "移動分類",
    },
    "move": {
        "en": "Move goods", "ru": "Переместить товары", "de": "Waren verschieben",
        "fr": "Déplacer les produits", "es": "Mover productos", "it": "Sposta prodotti",
        "pt-BR": "Mover produtos", "nl": "Producten verplaatsen", "tr": "Ürünleri taşı",
        "ar": "نقل المنتجات", "hi": "उत्पाद ले जाएँ", "id": "Pindahkan produk",
        "ja": "商品を移動", "ko": "상품 이동", "vi": "Chuyển hàng hóa", "zh-Hant": "移動商品",
    },
    "uncategorize": {
        "en": "Move to uncategorized", "ru": "Перенести в «Без категории»",
        "de": "In „Ohne Kategorie“ verschieben", "fr": "Déplacer vers « Sans catégorie »",
        "es": "Mover a «Sin categoría»", "it": "Sposta in «Senza categoria»",
        "pt-BR": "Mover para “Sem categoria”", "nl": "Naar ‘Geen categorie’ verplaatsen",
        "tr": "“Kategorisiz”e taşı", "ar": "النقل إلى «بدون فئة»",
        "hi": "“बिना श्रेणी” में ले जाएँ", "id": "Pindahkan ke “Tanpa kategori”",
        "ja": "「カテゴリなし」に移動", "ko": "“카테고리 없음”으로 이동",
        "vi": "Chuyển sang “Không có danh mục”", "zh-Hant": "移至「未分類」",
    },
    "markup": {
        "en": "Set markup", "ru": "Установить наценку", "de": "Aufschlag festlegen",
        "fr": "Définir la marge", "es": "Fijar margen", "it": "Imposta ricarico",
        "pt-BR": "Definir margem", "nl": "Opslag instellen", "tr": "Kâr payını ayarla",
        "ar": "تعيين الهامش", "hi": "मार्कअप तय करें", "id": "Atur markup",
        "ja": "値入率を設定", "ko": "마진 설정", "vi": "Đặt mức cộng giá", "zh-Hant": "設定加價",
    },
    "stock": {
        "en": "Change stock", "ru": "Изменить остаток", "de": "Bestand ändern",
        "fr": "Modifier le stock", "es": "Cambiar existencias", "it": "Modifica scorte",
        "pt-BR": "Alterar estoque", "nl": "Voorraad wijzigen", "tr": "Stok değiştir",
        "ar": "تعديل المخزون", "hi": "स्टॉक बदलें", "id": "Ubah stok", "ja": "在庫を変更",
        "ko": "재고 변경", "vi": "Thay đổi tồn kho", "zh-Hant": "變更庫存",
    },
}  # fmt: skip

CATEGORY_WORDING: Final = PreviewWording(
    key="agent.inventory.category",
    params=("action", "name", "goods", "new_name", "parent", "destination", "markup", "stock"),
    title={
        "en": "{action}: {name}",
        "ru": "{action}: {name}",
        "de": "{action}: {name}",
        "fr": "{action} : {name}",
        "es": "{action}: {name}",
        "it": "{action}: {name}",
        "pt-BR": "{action}: {name}",
        "nl": "{action}: {name}",
        "tr": "{action}: {name}",
        "ar": "{action}: {name}",
        "hi": "{action}: {name}",
        "id": "{action}: {name}",
        "ja": "{action}: {name}",
        "ko": "{action}: {name}",
        "vi": "{action}: {name}",
        "zh-Hant": "{action}：{name}",
    },
    fields=(
        PreviewField("action", ACTION, ACTIONS),
        PreviewField("name", CATEGORY),
        PreviewField("goods", GOODS),
        PreviewField("new_name", NEW_NAME),
        PreviewField("parent", PARENT, {"__root__": PARENT_ROOT}),
        PreviewField("destination", DESTINATION),
        PreviewField("markup", MARKUP),
        PreviewField("stock", STOCK),
    ),
)

DELETE_WORDING: Final = PreviewWording(
    key="agent.inventory.category_delete",
    params=("name", "goods"),
    title={
        "en": "Delete the category “{name}” and all its subcategories",
        "ru": "Удалить категорию «{name}» и все её подкатегории",
        "de": "Kategorie „{name}“ und alle Unterkategorien löschen",
        "fr": "Supprimer la catégorie « {name} » et toutes ses sous-catégories",
        "es": "Eliminar la categoría «{name}» y todas sus subcategorías",
        "it": "Elimina la categoria «{name}» e tutte le sue sottocategorie",
        "pt-BR": "Excluir a categoria “{name}” e todas as subcategorias",
        "nl": "Categorie ‘{name}’ en alle subcategorieën verwijderen",
        "tr": "“{name}” kategorisini ve tüm alt kategorilerini sil",
        "ar": "حذف الفئة «{name}» وجميع فئاتها الفرعية",
        "hi": "श्रेणी “{name}” और उसकी सभी उपश्रेणियाँ हटाएँ",
        "id": "Hapus kategori “{name}” dan semua subkategorinya",
        "ja": "カテゴリ「{name}」とすべてのサブカテゴリを削除",
        "ko": "“{name}” 카테고리 및 모든 하위 카테고리 삭제",
        "vi": "Xóa danh mục “{name}” và tất cả danh mục con",
        "zh-Hant": "刪除分類「{name}」及其所有子分類",
    },
    fields=(PreviewField("goods", UNCATEGORIZED_GOODS),),
)
