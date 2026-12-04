"""Product-name intelligence: brand, RAM, storage, colour and the clean model."""

import re
from dataclasses import dataclass
from typing import Final

from gorbusha.features.catalog.domain.price_intake.sheets import clean_text, compact

RAM_STORAGE: Final = re.compile(
    r"(?<!\d)(?P<ram>\d{1,2})\s*(?:GB|Gb|gb|G|ГБ|Гб|ТБ|TB)?\s*[/+]\s*"
    r"(?P<storage>\d{1,4})\s*(?P<unit>TB|Tb|ТБ|GB|Gb|ГБ|Гб|G)\b",
    re.IGNORECASE,
)
STORAGE: Final = re.compile(
    r"(?<!\d)(?P<storage>\d{1,4})\s*(?P<unit>TB|Tb|ТБ|GB|Gb|ГБ|Гб)\b",
    re.IGNORECASE,
)
MARKET_SUFFIX: Final = re.compile(r"(?i)\s*\((?:eac|ru|eu|us|global|cn|kz)\)")
EMPTY_PARENS: Final = re.compile(r"\(\s*\)")
BARE_IPHONE: Final = re.compile(r"^(?P<model>\d{2})(?![0-9])", re.IGNORECASE)

COLOR_PHRASES: Final = (
    "space black",
    "deep blue",
    "deep purple",
    "natural titanium",
    "desert titanium",
    "light blue",
    "light green",
    "midnight blue",
    "arctic grey",
    "luna grey",
    "meteor silver",
    "dark ash",
    "fresh blue",
    "fresh mint",
    "pitch black",
    "canvas white",
    "aero white",
    "apex silver",
    "graphite gray",
    "graphite grey",
    "midnight",
    "starlight",
    "obsidian",
    "titanium",
    "graphite",
    "silver",
    "gold",
    "black",
    "white",
    "blue",
    "green",
    "grey",
    "gray",
    "pink",
    "purple",
    "red",
    "yellow",
    "orange",
    "mint",
    "beige",
    "brown",
    "burgundy",
    "transparent",
)
COLOR_STEMS: Final = (
    "черн",
    "бел",
    "син",
    "голуб",
    "сер",
    "серебр",
    "зелен",
    "красн",
    "розов",
    "фиолетов",
    "желт",
    "оранж",
    "золот",
    "титан",
    "бежев",
    "бордов",
    "коричнев",
    "прозрачн",
    "графит",
    "мятн",
    "пудров",
)
COLOR_EN: Final = re.compile(
    r"\b(?:" + "|".join(re.escape(phrase) for phrase in COLOR_PHRASES) + r")\b",
    re.IGNORECASE,
)
COLOR_RU: Final = re.compile(
    r"\b(?:" + "|".join(f"{stem}\\w*" for stem in COLOR_STEMS) + r")\b",
    re.IGNORECASE,
)

BRANDS: Final = (
    ("Apple", ("apple", "iphone", "ipad", "macbook", "airpods", "apple watch")),
    ("Samsung", ("samsung", "galaxy")),
    ("Xiaomi", ("xiaomi", "redmi", "poco")),
    ("Google", ("google", "pixel")),
    ("Honor", ("honor",)),
    ("OnePlus", ("oneplus",)),
    ("Meta", ("meta", "oculus", "wayfarer", "ray-ban")),
    ("Whoop", ("whoop",)),
    ("HP", ("hp", "omen", "omnibook", "spectre", "envy")),
    ("Lenovo", ("lenovo", "ideapad", "legion", "thinkpad", "idea tab")),
    ("ASUS", ("asus", "vivobook", "zenbook", "rog")),
    ("Acer", ("acer", "aspire", "predator")),
    ("Huawei", ("huawei",)),
    ("Sony", ("sony", "playstation")),
    ("LG", ("lg",)),
    ("Haier", ("haier",)),
    ("Hisense", ("hisense",)),
    ("Tecno", ("tecno",)),
    ("Rikor", ("rikor",)),
    ("Amazfit", ("amazfit",)),
    ("JBL", ("jbl",)),
    ("Bose", ("bose",)),
    ("Anker", ("anker", "soundcore")),
    ("Logitech", ("logitech",)),
    ("Tineco", ("tineco",)),
    ("Dreame", ("dreame",)),
    ("Deppa", ("deppa",)),
    ("Prime Line", ("prime line",)),
    ("uBear", ("ubear",)),
    ("GP", ("gp",)),
    ("Einhell", ("einhell",)),
    ("Deko", ("deko",)),
    ("Denzel", ("denzel",)),
    ("AURUS", ("aurus",)),
    ("Hama", ("hama",)),
    ("Benq", ("benq",)),
    ("BagSpace", ("bagspace",)),
    ("Sumdex", ("sumdex",)),
    ("Bowers & Wilkins", ("bowers & wilkins",)),
)

GENERIC_SHEETS: Final = frozenset(
    compact(name)
    for name in (
        "",
        "sheet",
        "sheet1",
        "sheet2",
        "лист",
        "лист1",
        "лист2",
        "price",
        "prices",
        "прайс",
        "прайс-лист",
        "смартфоны",
        "аксессуары",
        "планшеты",
        "часы",
        "акустика",
        "аудио-видео",
        "аксы для тв",
        "телевизоры",
        "тех. для дома",
        "ноутбуки",
        "климат. тех.",
        "умный дом",
        "компьютерная техника",
        "сетевое о.",
        "печатная техника",
        "бытовая техника",
        "дача и ремонт",
        "preorder",
        "stock",
    )
)


@dataclass(frozen=True, slots=True)
class ProductParts:
    """What a raw product name says about the canonical fields."""

    brand: str | None
    model: str
    ram_gb: int | None
    storage_gb: int | None
    color: str | None


def infer_brand(name: str, sheet_name: str | None = None) -> str | None:
    """The sheet brand when it is a brand, otherwise the first hint in the name."""
    if sheet_name:
        sheet = clean_text(sheet_name)
        if compact(sheet) not in GENERIC_SHEETS and sheet:
            return sheet
    lowered = clean_text(name).casefold()
    if BARE_IPHONE.match(lowered) or lowered.startswith(
        ("iphone", "ipad", "macbook", "airpods", "apple watch", "apple")
    ):
        return "Apple"
    for canonical, aliases in BRANDS:
        for alias in aliases:
            if re.match(rf"^{re.escape(alias)}(?:\s|$|[-/])", lowered):
                return canonical
    for canonical, aliases in BRANDS:
        if any(alias in lowered for alias in aliases if len(alias) > 3):
            return canonical
    return None


def split_name(
    raw_name: str,
    *,
    brand: str | None = None,
    sheet_name: str | None = None,
    sku: str | None = None,
) -> ProductParts:
    """Split a raw product name into brand, model, memory, storage and colour."""
    cleaned = clean_text(raw_name)
    resolved = brand or infer_brand(cleaned, sheet_name)
    ram, storage = ram_storage(cleaned)
    color = extract_color(cleaned)
    model = cleaned
    if sku:
        model = re.sub(rf"(?<!\w){re.escape(sku)}(?!\w)", " ", model, flags=re.IGNORECASE)
    model = RAM_STORAGE.sub(" ", model)
    model = STORAGE.sub(" ", model)
    model = COLOR_EN.sub(" ", model)
    model = COLOR_RU.sub(" ", model)
    model = MARKET_SUFFIX.sub(" ", model)
    model = EMPTY_PARENS.sub(" ", model)
    if resolved:
        model = _drop_brand(model, resolved)
    model = clean_text(model).strip(" ,;:-—–")
    if resolved == "Apple" and BARE_IPHONE.match(model):
        model = f"iPhone {model}"
    if not model:
        model = cleaned
    return ProductParts(resolved, model, ram, storage, color)


def ram_storage(name: str) -> tuple[int | None, int | None]:
    """RAM and storage in gigabytes from `8+ 256Gb`, `4/128GB` or `512Gb SSD`."""
    pair = RAM_STORAGE.search(name)
    if pair is not None:
        return _gigabytes(pair.group("ram"), None), _gigabytes(
            pair.group("storage"), pair.group("unit")
        )
    single = STORAGE.search(name)
    if single is None:
        return None, None
    return None, _gigabytes(single.group("storage"), single.group("unit"))


def extract_color(name: str) -> str | None:
    """The last colour phrase mentioned in a product name."""
    matches = list(COLOR_EN.finditer(name)) + list(COLOR_RU.finditer(name))
    if not matches:
        return None
    found = max(matches, key=lambda match: match.start())
    return (
        clean_text(found.group(0)).title()
        if found.group(0).islower()
        else clean_text(found.group(0))
    )


def looks_like_sku(text: str) -> bool:
    """An uppercase model code with letters and digits, not a size token or a model number."""
    cleaned = clean_text(text)
    if not cleaned or len(cleaned) < 5 or len(cleaned) > 60:
        return False
    if cleaned != cleaned.upper():
        return False
    if cleaned.endswith(("GB", "TB", "ГБ", "ТБ")):
        return False
    if not any(char.isalpha() for char in cleaned) or not any(char.isdigit() for char in cleaned):
        return False
    return bool(re.fullmatch(r"[A-Z0-9][A-Z0-9/() .-]{3,59}", cleaned))


def _gigabytes(value: str, unit: str | None) -> int | None:
    amount = int(value)
    if unit and unit.upper().startswith(("T", "Т")):
        amount *= 1024
    return amount


def _drop_brand(model: str, brand: str) -> str:
    """Strip the brand itself, keeping product lines such as iPhone, iPad and Galaxy."""
    lowered = model.casefold()
    brand_name = brand.casefold()
    if lowered.startswith(brand_name + " ") or lowered == brand_name:
        return model[len(brand) :].lstrip()
    return model
