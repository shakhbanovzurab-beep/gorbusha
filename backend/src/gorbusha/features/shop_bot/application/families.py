"""Product families for the catalogue: `iPhone 16`, `MacBook Air 13`, `Samsung` and so on.

The catalogue is a price list of variants: storage, colour and country differ while the
family is the same model line. The classifier reads the name and brand, normalizes the
line and leaves unknown goods under their brand; this is the key the bot groups by.
"""

import json
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Final, Protocol

import structlog

from gorbusha.core.ai.calls import (
    CallClass,
    CallContext,
    CallOrigin,
    ModelRoute,
    PlatformAccount,
)
from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import ChatMessage, ChatRequest, Role, TextPart
from gorbusha.core.kernel.ids import new_id

log = structlog.stdlib.get_logger(__name__)

IPHONE = re.compile(
    r"\biPhone\s+(?:(?P<gen>\d{1,2})"
    r"(?:\s+(?P<variant>Pro Max|Pro|Plus|e|Air))?|(?P<line>Air|Duo))\b",
    re.IGNORECASE,
)
MACBOOK = re.compile(
    r"\bMacBook\s+(?P<line>Air|Pro|Neo)(?:\s+(?P<size>13|14|15|16))?\b",
    re.IGNORECASE,
)
IPAD = re.compile(
    r"\biPad\s+(?:(?P<line>Air|Pro|Mini)(?:\s+(?P<size>11|13))?|(?P<plain>\d+))?\b",
    re.IGNORECASE,
)
AIRPODS = re.compile(r"\bAirPods\b(?:\s+(?P<line>Pro|Max))?", re.IGNORECASE)
WATCH = re.compile(r"\bApple\s+Watch\b", re.IGNORECASE)
STORAGE = re.compile(r"\b(?P<size>\d+)\s*(?P<unit>Gb|GB|Tb|TB)\b")
COLOR = re.compile(
    r"\b(black|white|silver|grey|gray|space gray|space black|midnight|starlight|"
    r"natural|desert|pink|teal|ultramarine|lavender|blue|green|red|yellow|gold|"
    r"orange|purple|indigo|sky blue|cloud white|light gold)\b",
    re.IGNORECASE,
)
BRAND_FAMILIES: Final = {
    "google": "Pixel/OnePlus",
    "oneplus": "Pixel/OnePlus",
    "honor": "Huawei/Honor",
    "huawei": "Huawei/Honor",
    "xiaomi": "Xiaomi/Poco",
    "poco": "Xiaomi/Poco",
}
# Строки прайса приходят и без бренда: тогда марку называет само имя модели.
NAME_FAMILIES: Final = (
    ("samsung", "Samsung"),
    ("galaxy", "Samsung"),
    ("xiaomi", "Xiaomi/Poco"),
    ("redmi", "Xiaomi/Poco"),
    ("poco", "Xiaomi/Poco"),
    ("google pixel", "Pixel/OnePlus"),
    ("pixel", "Pixel/OnePlus"),
    ("oneplus", "Pixel/OnePlus"),
    ("huawei", "Huawei/Honor"),
    ("honor", "Huawei/Honor"),
    ("dyson", "Dyson"),
    ("dji", "DJI"),
    ("garmin", "Garmin"),
    ("meta", "Meta"),
    ("whoop", "Whoop"),
)


@dataclass(frozen=True, slots=True)
class Details:
    """What a buyer sees of one variant besides its family."""

    model: str
    storage: str
    color: str


class NamedProduct(Protocol):
    """What the family classifier reads: the name and the brand of one variant."""

    @property
    def name(self) -> str: ...

    @property
    def brand(self) -> str: ...


def family_of(product: NamedProduct) -> str:
    """The family a product belongs to: the line a buyer chooses before the variant."""
    name = product.name.strip()
    brand = product.brand.strip()
    if _is_apple(name, brand):
        found = _apple_family(name)
        if found:
            return found
    folded = brand.casefold()
    if folded in BRAND_FAMILIES:
        return BRAND_FAMILIES[folded]
    lower_name = name.casefold()
    for prefix, family in NAME_FAMILIES:
        if lower_name.startswith(prefix):
            return family
    return brand or "Другое"


def _is_apple(name: str, brand: str) -> bool:
    return brand.casefold() == "apple" or bool(
        re.match(r"^(?:Apple\s+)?(?:iPhone|MacBook|iPad|AirPods|Watch)\b", name, re.IGNORECASE)
    )


def _apple_family(name: str) -> str:  # noqa: PLR0911 — one branch per Apple line
    if found := IPHONE.search(name):
        if found.group("line"):
            return f"iPhone {found.group('line').title()}"
        generation = found.group("gen")
        variant = found.group("variant")
        return f"iPhone {generation}" + (f" {variant}" if variant else "")
    if found := MACBOOK.search(name):
        size = f" {found.group('size')}" if found.group("size") else ""
        return f"MacBook {found.group('line').title()}{size}"
    if found := IPAD.search(name):
        line = found.group("line")
        if found.group("plain") or line is None:
            return "iPad"
        size = f" {found.group('size')}" if found.group("size") else ""
        return f"iPad {line.title()}{size}"
    if found := AIRPODS.search(name):
        return "AirPods" + (f" {found.group('line').title()}" if found.group("line") else "")
    if WATCH.search(name):
        return "Apple Watch"
    return ""


def details_of(product: NamedProduct) -> Details:
    """The model, storage and colour a product card names separately from the price."""
    return details_from(product.name, product.brand)


def details_from(name: str, brand: str) -> Details:
    """The same details from a name and a brand, for a row that is not a `ShopProduct` yet."""
    clean = name.strip()
    storage = ""
    if found := STORAGE.search(clean):
        unit = "Тб" if found.group("unit").casefold() == "tb" else "Гб"
        storage = f"{found.group('size')} {unit}"
    color = found.group(1).title() if (found := COLOR.search(clean)) else ""
    model = family_of(_Named(name=name, brand=brand))
    return Details(model, storage, color)


@dataclass(frozen=True, slots=True)
class _Named:
    """A name and a brand for `family_of`, without building the whole product."""

    name: str
    brand: str


class FamilyClassifier:
    """Model lines from names: known Apple lines by rule, the rest by a small model call.

    The deterministic pass covers price lists with stable names; the model sees only the
    names still unknown, batched and cached for the life of the process. A failed call
    leaves the brand fallback, so the catalogue always opens.
    """

    def __init__(self, ai: AiProviders, route: ModelRoute | None) -> None:
        self._ai = ai
        self._route = route
        self._cache: dict[str, str] = {}

    async def families(self, products: tuple[NamedProduct, ...]) -> dict[int, str]:
        """The family of each product by its position in the page."""
        found: dict[int, str] = {}
        unknown: list[tuple[int, NamedProduct]] = []
        for index, product in enumerate(products):
            family = self._cache.get(product.name)
            if family is None:
                family = family_of(product)
                if family == "Другое":
                    unknown.append((index, product))
            found[index] = family
        if unknown and self._route is not None:
            names = tuple(dict.fromkeys(product.name for _, product in unknown))
            learned = await self._classify(names)
            for name, family in learned.items():
                self._cache[name] = family
            for index, product in unknown:
                found[index] = self._cache.get(product.name, family_of(product))
        return found

    async def _classify(self, names: tuple[str, ...]) -> dict[str, str]:
        if self._route is None:
            return {}
        prompt = (
            "Classify each product name into a short Russian family, the model line a "
            "buyer chooses before the variant: iPhone 16, iPhone 17 Pro, MacBook Air 13, "
            "Samsung, Xiaomi/Poco, Pixel/OnePlus, Huawei/Honor, AirPods, Apple Watch. "
            "Return only a JSON object mapping each exact name to its family; no Markdown, "
            "no explanations, no emoji."
        )
        request = ChatRequest(
            messages=(
                ChatMessage(Role.SYSTEM, (TextPart(prompt),)),
                ChatMessage(Role.USER, (TextPart("\n".join(names)[:6000]),)),
            ),
            max_output_tokens=1200,
            temperature=0.0,
        )
        context = CallContext(
            effect_key=f"shop_bot.classifier.{new_id()}"[:128],
            feature="shop_bot.classifier",
            call_class=CallClass.STANDARD,
            origin=CallOrigin.BACKGROUND,
            platform_account=PlatformAccount.SHOP_ASSISTANT,
            cross_border_consent=True,
            deadline=timedelta(seconds=20),
        )
        try:
            result = await self._ai.chat(context, self._route, request)
        except AiCallError as error:
            log.warning("Классификатор витрины не ответил", error=str(error)[:200])
            return {}
        return _families_from_json(result.text)


def _families_from_json(value: str) -> dict[str, str]:
    text = value.strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        raw = json.loads(text)
    except ValueError:
        return {}
    if not isinstance(raw, dict):
        return {}
    found: dict[str, str] = {}
    for name, family in raw.items():
        if isinstance(name, str) and isinstance(family, str) and family.strip():
            found[name.strip()] = family.strip()[:80]
    return found
