"""A safe GET from the documentation through one of the account's keys (G5.7)."""

import time
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from http import HTTPStatus
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.observability.log_context import bound_request_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.logs import ApiLogs, LogEntry
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import ApiKeyStatus, ApiScope, status_of
from gorbusha.features.api_access.infrastructure.records import ApiKeyRecord
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG, OpenProductFilter
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderFilter
from gorbusha.features.sales.contracts.open import OPEN_SALES

SCOPES = {
    "/v1/open/catalog/products": ApiScope.CATALOG_READ,
    "/v1/open/catalog/stock": ApiScope.STOCK_READ,
    "/v1/open/prices": ApiScope.PRICES_READ,
    "/v1/open/suppliers": ApiScope.SUPPLIERS_READ,
    "/v1/open/stores": ApiScope.STORES_READ,
    "/v1/open/orders": ApiScope.ORDERS_READ,
    "/v1/open/sales": ApiScope.SALES_READ,
}


@dataclass(frozen=True, slots=True)
class PlaygroundFacts:
    status: int
    duration_ms: int
    request_id: str
    body: object


class Playground:
    """Runs the read projection of a path as the chosen key would see it."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ports: PortDirectory,
        logs: ApiLogs,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._logs = logs

    async def run(self, access: ApiAccess, key_id: UUID, path: str) -> PlaygroundFacts:
        started = time.perf_counter()
        request_id = bound_request_id() or str(new_id())
        parsed = urlsplit(path)
        endpoint = parsed.path.rstrip("/")
        scope = SCOPES.get(endpoint)
        if scope is None:
            raise AppError("not_found", HTTPStatus.NOT_FOUND)
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            key = await session.scalar(
                select(ApiKeyRecord).where(
                    ApiKeyRecord.id == key_id,
                    ApiKeyRecord.account_id == access.account_id,
                )
            )
        if key is None:
            raise AppError("api_key_not_found", HTTPStatus.NOT_FOUND)
        if (
            status_of(key.status, key.expires_at, datetime.now().astimezone())
            is not ApiKeyStatus.ACTIVE
        ):
            raise AppError("api_key_not_active", HTTPStatus.CONFLICT)
        if scope.value not in key.scopes:
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        answer = await self._read(access, endpoint, parse_qs(parsed.query))
        duration = round((time.perf_counter() - started) * 1000)
        await self._logs.record(
            LogEntry(
                home=access.home,
                account_id=access.account_id,
                key_id=key.id,
                key_name=key.name,
                method="GET",
                path=endpoint,
                status=HTTPStatus.OK,
                duration_ms=duration,
                error_code=None,
                request_id=request_id,
                ip=None,
            )
        )
        return PlaygroundFacts(HTTPStatus.OK, duration, request_id, _plain(answer))

    async def _read(self, access: ApiAccess, endpoint: str, query: dict[str, list[str]]) -> object:
        catalog = await self._catalog(access, endpoint, query)
        if catalog is not None:
            return catalog
        return await self._commerce(access, endpoint, query)

    async def _catalog(
        self, access: ApiAccess, endpoint: str, query: dict[str, list[str]]
    ) -> object | None:
        kind = access.kind.value
        if endpoint == "/v1/open/catalog/products":
            values = query.get("supplier_id", [None])
            return await self._ports.get(OPEN_CATALOG).products(
                access.home,
                access.account_id,
                kind,
                OpenProductFilter(
                    query=_first(query, "query"),
                    supplier_id=UUID(values[0]) if values[0] else None,
                    category=_first(query, "category"),
                    limit=_limit(query),
                    cursor=_first(query, "cursor"),
                ),
            )
        if endpoint == "/v1/open/catalog/stock":
            return await self._ports.get(OPEN_CATALOG).stock(
                access.home,
                access.account_id,
                kind,
                tuple(item for item in (_first(query, "sku") or "").split(",") if item),
            )
        if endpoint == "/v1/open/prices":
            price_items, _cursor = await self._ports.get(OPEN_CATALOG).prices(
                access.home, access.account_id, kind, limit=_limit(query)
            )
            return {"items": price_items}
        if endpoint == "/v1/open/suppliers":
            supplier_items, _cursor = await self._ports.get(OPEN_CATALOG).suppliers(
                access.home, limit=_limit(query)
            )
            return {"items": supplier_items}
        return None

    async def _commerce(
        self, access: ApiAccess, endpoint: str, query: dict[str, list[str]]
    ) -> object:
        if endpoint == "/v1/open/stores":
            store_items, _cursor = await self._ports.get(OPEN_ORDERS).stores(
                access.home, access.account_id, limit=_limit(query)
            )
            return {"items": store_items}
        if endpoint == "/v1/open/orders":
            order_page = await self._ports.get(OPEN_ORDERS).list(
                access.home,
                access.account_id,
                access.kind.value,
                OpenOrderFilter(limit=_limit(query)),
            )
            return {"items": order_page.items}
        sale_page = await self._ports.get(OPEN_SALES).list(
            access.home, access.account_id, limit=_limit(query)
        )
        return {"items": sale_page.items}


def _first(query: dict[str, list[str]], name: str) -> str | None:
    values = query.get(name)
    return None if not values else values[0]


def _limit(query: dict[str, list[str]]) -> int:
    value = _first(query, "limit")
    try:
        return max(1, min(int(value or "50"), 200))
    except ValueError:
        return 50


def _plain(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    return _container(value)


def _container(value: object) -> object:
    if is_dataclass(value):
        return {
            key: _plain(item)
            for key, item in asdict(value).items()  # type: ignore[arg-type]
        }
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    return value
