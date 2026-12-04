"""Mapping of flags, country names and category emoji onto region codes."""

import re
from dataclasses import dataclass
from typing import Final

from gorbusha.features.catalog.domain.price_intake.sheets import clean_text

FLAG: Final = re.compile(r"([\U0001F1E6-\U0001F1FF])([\U0001F1E6-\U0001F1FF])")
CATEGORY_EMOJI: Final = frozenset({"👓", "⌚", "🎧", "🖱", "🖊", "🎮", "📷", "🔋", "💡"})

# Двухбуквенные коды, которые встречаются в прайсах и вокруг них.
ISO_CODES: Final = frozenset(
    {
        "AE",
        "AR",
        "AT",
        "AU",
        "BE",
        "BG",
        "BR",
        "BY",
        "CA",
        "CH",
        "CL",
        "CN",
        "CO",
        "CZ",
        "DE",
        "DK",
        "EE",
        "EG",
        "ES",
        "EU",
        "FI",
        "FR",
        "GB",
        "GE",
        "GR",
        "HK",
        "HR",
        "HU",
        "ID",
        "IE",
        "IL",
        "IN",
        "IT",
        "JP",
        "KZ",
        "KR",
        "LT",
        "LV",
        "MA",
        "MX",
        "MY",
        "NL",
        "NO",
        "NZ",
        "PH",
        "PL",
        "PT",
        "RO",
        "RS",
        "RU",
        "SA",
        "SE",
        "SG",
        "SK",
        "TH",
        "TR",
        "TW",
        "UA",
        "US",
        "UZ",
        "VN",
        "ZA",
    }
)

COUNTRY_NAMES: Final = {
    "австралия": "AU",
    "австрия": "AT",
    "беларусь": "BY",
    "бельгия": "BE",
    "бразилия": "BR",
    "великобритания": "GB",
    "вьетнам": "VN",
    "германия": "DE",
    "гонконг": "HK",
    "дания": "DK",
    "европа": "EU",
    "евросоюз": "EU",
    "египет": "EG",
    "израиль": "IL",
    "индия": "IN",
    "испания": "ES",
    "италия": "IT",
    "казахстан": "KZ",
    "канада": "CA",
    "китай": "CN",
    "корея": "KR",
    "малайзия": "MY",
    "мексика": "MX",
    "нидерланды": "NL",
    "новая зеландия": "NZ",
    "оаэ": "AE",
    "польша": "PL",
    "португалия": "PT",
    "россия": "RU",
    "румыния": "RO",
    "саудовская аравия": "SA",
    "сербия": "RS",
    "сингапур": "SG",
    "словакия": "SK",
    "сша": "US",
    "таиланд": "TH",
    "турция": "TR",
    "узбекистан": "UZ",
    "украина": "UA",
    "финляндия": "FI",
    "франция": "FR",
    "хорватия": "HR",
    "чехия": "CZ",
    "швейцария": "CH",
    "швеция": "SE",
    "эстония": "EE",
    "юар": "ZA",
    "южная африка": "ZA",
    "южная корея": "KR",
    "япония": "JP",
    "australia": "AU",
    "austria": "AT",
    "belgium": "BE",
    "brazil": "BR",
    "canada": "CA",
    "china": "CN",
    "czech republic": "CZ",
    "denmark": "DK",
    "egypt": "EG",
    "europe": "EU",
    "finland": "FI",
    "france": "FR",
    "germany": "DE",
    "great britain": "GB",
    "hong kong": "HK",
    "india": "IN",
    "indonesia": "ID",
    "israel": "IL",
    "italy": "IT",
    "japan": "JP",
    "kazakhstan": "KZ",
    "korea": "KR",
    "malaysia": "MY",
    "mexico": "MX",
    "netherlands": "NL",
    "new zealand": "NZ",
    "poland": "PL",
    "portugal": "PT",
    "romania": "RO",
    "russia": "RU",
    "saudi arabia": "SA",
    "serbia": "RS",
    "singapore": "SG",
    "slovakia": "SK",
    "south korea": "KR",
    "spain": "ES",
    "sweden": "SE",
    "switzerland": "CH",
    "thailand": "TH",
    "turkey": "TR",
    "uae": "AE",
    "uk": "GB",
    "united arab emirates": "AE",
    "united kingdom": "GB",
    "united states": "US",
    "usa": "US",
    "uzbekistan": "UZ",
    "vietnam": "VN",
}


@dataclass(frozen=True, slots=True)
class RegionHint:
    """A detected place: a country code or a supplier's category emoji."""

    code: str | None = None
    category_emoji: str | None = None
    raw: str = ""


def flag_code(text: str) -> str | None:
    """The ISO code of the first flag in the text, or None."""
    match = FLAG.search(text)
    if match is None:
        return None
    return "".join(chr(ord("A") + ord(letter) - 0x1F1E6) for letter in match.groups())


def detect_region(text: str) -> RegionHint | None:
    """Find the first place marker in a cell or product line."""
    cleaned = clean_text(text)
    if not cleaned:
        return None
    flag = flag_code(cleaned)
    if flag is not None:
        return RegionHint(code=flag, raw=cleaned)
    for emoji in CATEGORY_EMOJI:
        if emoji in cleaned:
            return RegionHint(category_emoji=emoji, raw=cleaned)
    lowered = cleaned.casefold()
    for name in sorted(COUNTRY_NAMES, key=len, reverse=True):
        if name in lowered:
            return RegionHint(code=COUNTRY_NAMES[name], raw=cleaned)
    for token in re.findall(r"(?<![A-Za-z0-9])[A-Za-z]{2}(?![A-Za-z0-9])", cleaned):
        if token.upper() in ISO_CODES:
            return RegionHint(code=token.upper(), raw=cleaned)
    return None


def strip_region(text: str) -> str:
    """Remove flags, known country names and category emoji from a product name."""
    cleaned = clean_text(text)
    cleaned = FLAG.sub(" ", cleaned)
    for emoji in CATEGORY_EMOJI:
        cleaned = cleaned.replace(emoji, " ")
    lowered = cleaned.casefold()
    for name in sorted(COUNTRY_NAMES, key=len, reverse=True):
        start = lowered.find(name)
        if start >= 0:
            cleaned = cleaned[:start] + " " + cleaned[start + len(name) :]
            lowered = cleaned.casefold()
    return clean_text(cleaned)
