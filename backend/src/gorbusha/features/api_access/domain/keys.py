"""API keys, their scopes and the two account kinds (G5.1).

A key is a high-entropy secret shown once. The platform stores only the prefix used to find
it and the SHA-256 of the whole secret, compared in constant time. A scope is allowed only
when the account kind can use its route: a store never writes another supplier's prices and
a supplier never records a store's sales.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final


class ApiScope(StrEnum):
    """One permission an external key may carry."""

    CATALOG_READ = "catalog:read"
    PRICES_READ = "prices:read"
    PRICES_WRITE = "prices:write"
    STOCK_READ = "stock:read"
    STOCK_WRITE = "stock:write"
    ORDERS_READ = "orders:read"
    ORDERS_WRITE = "orders:write"
    SUPPLIERS_READ = "suppliers:read"
    STORES_READ = "stores:read"
    SALES_READ = "sales:read"
    SALES_WRITE = "sales:write"
    WEBHOOKS_MANAGE = "webhooks:manage"
    TELEGRAM_MANAGE = "telegram:manage"


class ApiEnvironment(StrEnum):
    LIVE = "live"
    TEST = "test"


class ApiKeyStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"


class WebhookEvent(StrEnum):
    """The facts an endpoint may subscribe to."""

    PRICE_CHANGED = "catalog.price_changed"
    STOCK_CHANGED = "catalog.stock_changed"
    PRICE_LIST_UPDATED = "price_list.updated"
    ORDER_CREATED = "order.created"
    ORDER_STATUS_CHANGED = "order.status_changed"
    SALE_RECORDED = "sale.recorded"


class TelegramMode(StrEnum):
    WEBHOOK = "webhook"
    POLLING = "polling"


SUPPLIER_SCOPES: Final = frozenset(
    {
        ApiScope.CATALOG_READ,
        ApiScope.PRICES_READ,
        ApiScope.PRICES_WRITE,
        ApiScope.STOCK_READ,
        ApiScope.STOCK_WRITE,
        ApiScope.ORDERS_READ,
        ApiScope.ORDERS_WRITE,
        ApiScope.STORES_READ,
        ApiScope.WEBHOOKS_MANAGE,
        ApiScope.TELEGRAM_MANAGE,
    }
)
# У магазина нет `prices:read`: закупочная цена поставщика — его коммерческая тайна
# (inv-8). Магазину цена видна только как sale price в каталоге и рынке.
STORE_SCOPES: Final = frozenset(
    {
        ApiScope.CATALOG_READ,
        ApiScope.STOCK_READ,
        ApiScope.ORDERS_READ,
        ApiScope.ORDERS_WRITE,
        ApiScope.SUPPLIERS_READ,
        ApiScope.SALES_READ,
        ApiScope.SALES_WRITE,
        ApiScope.WEBHOOKS_MANAGE,
        ApiScope.TELEGRAM_MANAGE,
    }
)
SCOPES_BY_KIND: Final = {"supplier": SUPPLIER_SCOPES, "store": STORE_SCOPES}
RATE_LIMITS: Final = frozenset({60, 300, 600, 3000})
SECRET_PREFIX_LENGTH: Final = 24
KIND_SHORT: Final = {"supplier": "sup", "store": "store"}


@dataclass(frozen=True, slots=True)
class IssuedSecret:
    """A new secret and the two facts stored for it."""

    secret: str
    prefix: str
    digest: str


def allowed_scopes(kind: str) -> frozenset[ApiScope]:
    """The scopes this account kind may put on a key."""
    return SCOPES_BY_KIND[kind]


def check_scopes(kind: str, scopes: list[ApiScope]) -> frozenset[ApiScope]:
    """The scopes, or a refusal when one is outside the kind or the list is empty."""
    if not scopes:
        raise ScopeNotAllowedError
    wanted = frozenset(scopes)
    if not wanted <= allowed_scopes(kind):
        raise ScopeNotAllowedError
    return wanted


class ScopeNotAllowedError(ValueError):
    """A scope outside the account kind, or no scope at all."""


class RateLimitInvalidError(ValueError):
    """A rate limit outside the four plans of the contract."""


def check_rate_limit(value: int) -> int:
    if value not in RATE_LIMITS:
        raise RateLimitInvalidError
    return value


def issue_secret(environment: ApiEnvironment, kind: str) -> IssuedSecret:
    """A fresh `sk_live_sup_…` secret, its lookup prefix and its digest."""
    random = secrets.token_urlsafe(32).replace("-", "").replace("_", "")
    secret = f"sk_{environment.value}_{KIND_SHORT[kind]}_{random}"
    return IssuedSecret(
        secret=secret,
        prefix=secret[:SECRET_PREFIX_LENGTH],
        digest=digest_of(secret),
    )


def digest_of(secret: str) -> str:
    """The stored digest: SHA-256 of the whole secret."""
    return hashlib.sha256(secret.encode()).hexdigest()


def prefix_of(secret: str) -> str:
    """The stored lookup prefix of a presented secret."""
    return secret[:SECRET_PREFIX_LENGTH]


def display_prefix(prefix: str) -> str:
    """The part a screen shows after creation."""
    return f"{prefix[:15]}…" if len(prefix) > 15 else prefix


def status_of(status: str, expires_at: datetime | None, now: datetime) -> ApiKeyStatus:
    """The stored status with `active` turned into `expired` once its time has passed."""
    if status == ApiKeyStatus.REVOKED:
        return ApiKeyStatus.REVOKED
    if expires_at is not None and expires_at <= now:
        return ApiKeyStatus.EXPIRED
    return ApiKeyStatus.ACTIVE
