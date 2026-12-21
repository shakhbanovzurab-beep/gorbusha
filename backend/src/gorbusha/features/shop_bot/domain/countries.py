"""Country codes, flags and Russian names for the Telegram showcase."""

from typing import Final

COUNTRY_NAMES: Final = {
    "AE": "ОАЭ",
    "AR": "Аргентина",
    "AT": "Австрия",
    "AU": "Австралия",
    "BE": "Бельгия",
    "BG": "Болгария",
    "BR": "Бразилия",
    "BY": "Беларусь",
    "CA": "Канада",
    "CH": "Швейцария",
    "CL": "Чили",
    "CN": "Китай",
    "CO": "Колумбия",
    "CZ": "Чехия",
    "DE": "Германия",
    "DK": "Дания",
    "EE": "Эстония",
    "EG": "Египет",
    "ES": "Испания",
    "EU": "Европа",
    "FI": "Финляндия",
    "FR": "Франция",
    "GB": "Великобритания",
    "GE": "Грузия",
    "GR": "Греция",
    "HK": "Гонконг",
    "HR": "Хорватия",
    "HU": "Венгрия",
    "ID": "Индонезия",
    "IE": "Ирландия",
    "IL": "Израиль",
    "IN": "Индия",
    "IT": "Италия",
    "JP": "Япония",
    "KR": "Корея",
    "KZ": "Казахстан",
    "LT": "Литва",
    "LV": "Латвия",
    "MA": "Марокко",
    "MX": "Мексика",
    "MY": "Малайзия",
    "NL": "Нидерланды",
    "NO": "Норвегия",
    "NZ": "Новая Зеландия",
    "PH": "Филиппины",
    "PL": "Польша",
    "PT": "Португалия",
    "RO": "Румыния",
    "RS": "Сербия",
    "RU": "Россия",
    "SA": "Саудовская Аравия",
    "SE": "Швеция",
    "SG": "Сингапур",
    "SK": "Словакия",
    "TH": "Таиланд",
    "TR": "Турция",
    "TW": "Тайвань",
    "UA": "Украина",
    "US": "США",
    "UZ": "Узбекистан",
    "VN": "Вьетнам",
    "ZA": "ЮАР",
}
_NAME_CODES: Final = {name.casefold(): code for code, name in COUNTRY_NAMES.items()}
_ALIASES: Final = {
    "uae": "AE",
    "uk": "GB",
    "usa": "US",
    "united arab emirates": "AE",
    "united kingdom": "GB",
    "united states": "US",
    "south korea": "KR",
}


def country_code(value: str) -> str:
    """The two-letter code of a code or a known country name; empty when unknown."""
    text = value.strip()
    if len(text) == 2 and text.isascii() and text.isalpha():
        return text.upper()
    key = text.casefold()
    return _NAME_CODES.get(key) or _ALIASES.get(key, "")


def country_flag(code: str) -> str:
    """The regional-indicator flag of a two-letter code; an empty string otherwise."""
    value = code.strip().upper()
    if len(value) != 2 or not value.isascii() or not value.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in value)


def country_name(value: str) -> str:
    """The Russian name of a country code, or the text itself when it is already a name."""
    text = value.strip()
    code = country_code(text)
    return COUNTRY_NAMES.get(code, text if text else code)


def country_label(value: str) -> str:
    """A flag and the Russian name, as the showcase shows a country (UAE as 🇦🇪 and its name)."""
    return f"{country_flag(country_code(value))} {country_name(value)}".strip()
