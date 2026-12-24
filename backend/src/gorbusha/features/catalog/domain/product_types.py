"""Which type a product or a category name names: a phone, a case, headphones.

A name is read twice: by the model lines every supplier writes the same way in Latin letters
("iPhone", "Galaxy Buds") and by the vocabulary of `type_words` in the platform's languages.
An accessory says what it is for, so "iPhone 18 Case" is a case and its target is a phone.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

from gorbusha.features.catalog.domain.matching import normalize
from gorbusha.features.catalog.domain.type_words import (
    ACCESSORY_TYPES,
    ACCESSORY_WORDS,
    BROADER,
    DEVICE_WORDS,
    FOR_AFTER,
    FOR_BEFORE,
)
from gorbusha.features.catalog.domain.vocabulary import Vocabulary

_WORDS: Final = Vocabulary({**ACCESSORY_WORDS, **DEVICE_WORDS})
# Линейки моделей: имя собственное, одинаковое в любом языке. Порядок важен.
_LINES: Final = tuple(
    (kind, re.compile(rf"(?<!\w)(?:{pattern})", re.IGNORECASE))
    for kind, pattern in (
        ("headphones", r"airpods|earpods|(?:free|galaxy |redmi |pixel )?buds\b|buds\d|w[hf] ?1000"),
        ("speaker", r"homepod|jbl (?:charge|flip|xtreme|go|clip|partybox)|partybox|sonos"),
        ("tv", r"apple tv"),
        ("vr", r"(?:meta |oculus )?quest \d|vision pro|playstation vr|pico \d"),
        ("glasses", r"ray ?bans?\b|wayfarer|skyler|headliner|oakley meta|^meta (?!quest|portal)\w"),
        ("band", r"whoop|galaxy (?:fit|ring)|fitbit|oura|(?:mi |smart |redmi )?band \d"),
        (
            "watch",
            r"(?:apple |galaxy |pixel |redmi |honor )?watch(?! (?:strap|band|case))\b"
            r"|series (?:se |ultra )?\d+ \d\dmm|garmin|fenix|forerunner",
        ),
        (
            "tablet",
            r"ipad|(?:galaxy|samsung|lenovo) tab|matepad|mediapad|pixel tablet|idea tab"
            r"|\w+ pad\b|pad \d|tab [asmp]?\d",
        ),
        (
            "laptop",
            r"macbook|omnibook|ideapad|thinkpad|thinkbook|legion|yoga|galaxy book|matebook"
            r"|magicbook|zenbook|vivobook|surface laptop|spectre|pavilion"
            # Диагональ, за которой назван процессор.
            r"|(?<![\d/.])1[3-8](?:\.\d)? (?:intel|amd|core)\b",
        ),
        ("desktop", r"imac|ideacentre|mac (?:mini|studio|pro|\d\d)\b"),
        ("console", r"playstation|ps[45]\b(?!\.)|xbox|nintendo|steam deck"),
        ("drone", r"dji (?:mini|mavic|air|neo|avata|flip|flycart|inspire|phantom)"),
        ("camera", r"gopro|insta360|osmo"),
        ("vacuum", r"dyson (?:v\d+|gen ?\d|360)|roborock|dreame (?!pm)"),
        ("hair", r"supersonic|airwrap|airstrait|corrale"),
        ("climate", r"dyson (?:purifier|hot|cool|[tph]p?\d+)"),
        (
            "phone",
            r"iphone|samsung (?:[asmf]\d|z ?f)|galaxy (?:[asmf] ?\d|[asmfz]\b|z ?f|note)"
            r"|redmi(?: note| a?\d|$)|poco|pixel(?: \d|$)|(?:xiaomi|mi) \d{1,2}(?![\dw])"
            r"|honor (?:\d|x\d|magic ?\d)|magic ?\d|oneplus (?:\d|nord)|nothing phone"
            r"|huawei (?:pura|mate|nova)|razr|mix (?:flip|fold)",
        ),
        # Детали компьютера: память, корпус, его вентилятор «120x120», блок питания «750W …».
        (
            "component",
            r"(?:so )?dimm\b|mi[dn]i ?tower|cooler for cpu|(?:80|92|120|140)x(?:80|92|120|140)\b"
            r"|(?<=^)\d{3,4}w (?!.*(?:usb|type c|gan))",
        ),
    )
)  # fmt: skip
_MEMORY: Final = re.compile(r"(?<!\d)\d{1,4} ?(?:gb|tb)\b")
# Футляр в комплекте и корпус часов — часть самого товара, а не чехол к нему.
_OWN_CASE: Final = re.compile(r"\b(?:magsafe |wireless )?charging case\b|\+ clear case\b")
_POD_CASE: Final = re.compile(r"\bwireless case\b")
_WATCH_BODY: Final = re.compile(
    r"\b(?:series|ultra|se)\b.*\b\d\dmm\b.*\bcase\b"
    # Модель и размер в начале названия: дальше идёт ремешок из комплекта.
    r"|^(?:apple )?(?:watch )?(?:(?:series|ultra|se|s) ?)+\d{1,2} \d\d(?:mm)?\b"
)
_FOR: Final = re.compile(rf"\b(?:{FOR_BEFORE})\b")
_FOR_AFTER: Final = re.compile(rf"(?:{FOR_AFTER})")
# «Для дома», «for CPU» — назначение самого товара, а не устройство, к которому он подходит.
_PURPOSES: Final = frozenset({"home", "smart_home", "kitchen", "audio", "wearables", "component"})
_COMPUTERS: Final = frozenset({"laptop", "desktop"})
_LEADING: Final = 3


@dataclass(frozen=True, slots=True)
class TypeReading:
    """The type a name says, what an accessory is for, and the words left without them."""

    kind: str
    target: str
    rest: str
    # Тип назвала линейка или начало названия, а не слово из середины описания.
    sure: bool = False


@lru_cache(maxsize=16_384)
def read_type(name: str) -> TypeReading:
    """The one type of a name; empty when neither a line nor a word of it is known.

    An accessory's word wins over the device it names, unless the name states a memory: a phone
    has one and its case has not.
    """
    text = normalize(name)
    line = _line_of(text)
    plain = _OWN_CASE.sub(" ", text)
    named, rest = _WORDS.read(_POD_CASE.sub(" ", plain) if line == "headphones" else plain)
    kind, target = _chosen(text, line, named)
    sure = bool(line) or kind in _WORDS.read(" ".join(text.split()[:_LEADING]))[0]
    return TypeReading(kind, target, rest, sure and bool(kind))


def _chosen(text: str, line: str, named: tuple[str, ...]) -> tuple[str, str]:
    """The type and the device it is for, among everything the name mentions."""
    device, extra = _device_and_extra(line, named)
    if extra == "storage" and line in _COMPUTERS and not _FOR.search(text):
        return line, ""
    whole = _MEMORY.search(text) is not None or _WATCH_BODY.search(text) is not None
    if extra and (extra == "storage" or not (whole and device)):
        return extra, device
    if device and device not in _PURPOSES and _only_meant_for(text):
        return "accessories", device
    return device, ""


def _device_and_extra(line: str, named: tuple[str, ...]) -> tuple[str, str]:
    """The device and the accessory a name mentions; each may be empty."""
    devices = [kind for kind in named if kind not in ACCESSORY_TYPES]
    extras = [kind for kind in named if kind in ACCESSORY_TYPES]
    # «Desktop Speaker»: настольный — это про колонку.
    return line or _first(devices, vague="desktop"), _first(extras, vague="accessories")


def _first(kinds: list[str], *, vague: str) -> str:
    """The first type that says more than the vague one, else the first of all."""
    return next((kind for kind in kinds if kind != vague), next(iter(kinds), ""))


def _only_meant_for(text: str) -> bool:
    """Whether the devices of a name stand only where it says what the thing is for."""
    before = _FOR.split(text, maxsplit=1)
    if len(before) > 1:
        return not _mentions_device(before[0])
    after = _FOR_AFTER.split(text, maxsplit=1)
    return len(after) > 1 and _mentions_device(after[0]) and not _mentions_device(after[1])


def _mentions_device(text: str) -> bool:
    return bool(_line_of(text)) or any(kind not in ACCESSORY_TYPES for kind in _WORDS.read(text)[0])


def _line_of(text: str) -> str:
    return next((kind for kind, pattern in _LINES if pattern.search(text)), "")


def with_broader(kind: str) -> frozenset[str]:
    """The type and every wider one it belongs to; empty for no type."""
    return frozenset({kind, *BROADER.get(kind, ())}) if kind else frozenset()
