"""The values the catalogue editor accepts for a product's fields; an invalid one is refused."""

from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.catalog.domain.categories import ProductCategory


def checked_category(value: object) -> str:
    """The category as its column keeps it."""
    try:
        return ProductCategory(str(value)).value
    except ValueError as error:
        raise AppError("category_unknown", HTTPStatus.UNPROCESSABLE_CONTENT) from error


def text_or_none(value: object, field: str) -> str | None:
    """A trimmed text or none; an overlong one is refused."""
    limit = 32 if field == "storage" else 60
    text = "" if value is None else str(value).strip()
    if len(text) > limit:
        raise AppError("product_text_too_long", HTTPStatus.UNPROCESSABLE_CONTENT)
    return text or None


def money(value: object) -> Decimal:
    """A non-negative price with kopecks."""
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (ArithmeticError, ValueError) as error:
        raise AppError("product_money_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    if amount < 0:
        raise AppError("product_money_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return amount


def stock(value: object) -> int:
    """A non-negative whole quantity."""
    try:
        amount = int(str(value))
    except ValueError as error:
        raise AppError("product_stock_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    if amount < 0:
        raise AppError("product_stock_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return amount


def country_preferences(value: object) -> dict[str, str | None]:
    """The chosen price list of each country, with a two-letter code as the key."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise AppError("country_preferences_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    found: dict[str, str | None] = {}
    for raw_country, raw_list in value.items():
        country = str(raw_country).strip().upper()
        if len(country) != 2 or not country.isalpha():
            raise AppError("country_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if raw_list is None:
            found[country] = None
            continue
        try:
            found[country] = str(UUID(str(raw_list)))
        except ValueError as error:
            raise AppError("price_list_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
    return found
