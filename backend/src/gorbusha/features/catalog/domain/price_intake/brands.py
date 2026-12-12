"""The brands the platform knows and what a sheet's name says: a brand, a category or nothing."""

from typing import Final

from gorbusha.features.catalog.domain.price_intake.sheets import clean_text, compact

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
    ("Dyson", ("dyson",)),
    ("Nintendo", ("nintendo", "switch 2", "switch oled")),
    ("Microsoft", ("microsoft", "xbox", "surface")),
    ("Valve", ("valve", "steam deck")),
    ("DJI", ("dji", "osmo", "mavic", "mini 4 pro")),
    ("GoPro", ("gopro",)),
    ("Insta360", ("insta360",)),
    ("Garmin", ("garmin",)),
    ("Philips", ("philips",)),
    ("Bosch", ("bosch",)),
    ("Braun", ("braun",)),
    ("Marshall", ("marshall",)),
    ("Sennheiser", ("sennheiser",)),
    ("Beats", ("beats",)),
    ("Nothing", ("nothing phone", "nothing ear", "cmf")),
    ("Realme", ("realme",)),
    ("Vivo", ("vivo",)),
    ("OPPO", ("oppo",)),
    ("Motorola", ("motorola", "moto")),
    ("Nokia", ("nokia",)),
    ("Infinix", ("infinix",)),
    ("Amazon", ("amazon", "kindle", "echo dot")),
    ("Canon", ("canon",)),
    ("Nikon", ("nikon",)),
    ("Fujifilm", ("fujifilm", "instax")),
    ("Roborock", ("roborock",)),
    ("Ecovacs", ("ecovacs",)),
    ("iRobot", ("irobot", "roomba")),
    ("Polaris", ("polaris",)),
    ("Redmond", ("redmond",)),
    ("Tefal", ("tefal",)),
    ("Karcher", ("karcher", "kärcher")),
    ("Яндекс", ("яндекс", "yandex")),
    ("Sber", ("sber", "сбер")),
)
# Листы с общими именами: не бренд и не категория.
PLAIN_SHEETS: Final = frozenset(
    compact(name)
    for name in ("", "sheet", "sheet1", "sheet2", "sheet3", "лист", "лист1", "лист2", "лист3",
                 "price", "prices", "pricelist", "прайс", "прайс-лист", "прайслист", "data",
                 "данные", "товары", "products", "preorder", "предзаказ", "stock", "остатки")
)  # fmt: skip


def sheet_brand(sheet_name: str) -> str | None:
    """The brand a sheet is named after, when its name is a known brand."""
    sheet = clean_text(sheet_name)
    lowered = sheet.casefold()
    for canonical, aliases in BRANDS:
        if lowered == canonical.casefold() or lowered in aliases:
            return canonical
    return None


def sheet_category(sheet_name: str) -> str | None:
    """The category a sheet is named after: neither a plain name nor a brand."""
    sheet = clean_text(sheet_name)
    if compact(sheet) in PLAIN_SHEETS or sheet_brand(sheet) is not None or sheet.isdigit():
        return None
    return sheet[:120] or None
