"""The open read API: catalogue projections and scope checks (G5.2)."""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import cast

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kv.rate_limits import RateDecision, RateLimit
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.authentication import ApiKeyAuthenticator
from gorbusha.features.api_access.application.keys import ApiKeys, KeyDraft
from gorbusha.features.api_access.application.logs import ApiLogs
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.channels.http.open_access import OpenGuard
from gorbusha.features.api_access.channels.http.open_reads import (
    build_open_catalog_router,
    build_open_prices_router,
)
from gorbusha.features.api_access.domain.keys import ApiScope
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG, OpenProductFilter
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
    PublicAccountReader,
    Viewer,
)
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.catalog.test_market import row, seed_store, seed_supplier
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Allow:
    async def check(self, limit: RateLimit, subject: str) -> RateDecision:
        del subject
        return RateDecision(allowed=True, remaining=limit.burst, retry_after=timedelta(0))


class Accounts:
    def __init__(self) -> None:
        self.known: dict[uuid.UUID, AccountKind] = {}

    def add(self, org: uuid.UUID, kind: AccountKind) -> None:
        self.known[org] = kind

    async def public_account(self, session: object, org_id: uuid.UUID) -> PublicAccount | None:
        del session
        kind = self.known.get(org_id)
        return (
            None
            if kind is None
            else PublicAccount(org_id, kind, AccountStatus.ACTIVE, "Компания", "")
        )


def access(org: uuid.UUID, user: uuid.UUID, kind: AccountKind) -> ApiAccess:
    return ApiAccess(Home.RU, org, user, kind, Viewer(user_id=user, account_id=org))


async def test_products_and_stock_are_scoped_by_side(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(
        homes,
        (
            row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),
            row("Samsung S24", "Samsung", "69990", "SAM-S24", 4),
        ),
    )
    _, store = await seed_store(homes)
    catalog = OpenCatalogService(homes.transactions)

    for_store = await catalog.products(Home.RU, store, "store", OpenProductFilter())
    for_supplier = await catalog.products(
        Home.RU, supplier, "supplier", OpenProductFilter(query="Apple")
    )
    stock = await catalog.stock(Home.RU, store, "store", ("APL-15", "SAM-S24", "NONE"))

    assert {item.name for item in for_store.items} == {"Apple iPhone 15", "Samsung S24"}
    assert [item.name for item in for_supplier.items] == ["Apple iPhone 15"]
    assert {item.sku: item.stock for item in stock} == {"APL-15": 12, "SAM-S24": 4}


async def test_a_store_sees_the_chosen_supplier_row_not_only_the_cheapest(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    pricey = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    cheap = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "69990", "SAM-15", 4),))
    _, store = await seed_store(homes)
    catalog = OpenCatalogService(homes.transactions)

    chosen = await catalog.products(Home.RU, store, "store", OpenProductFilter(supplier_id=pricey))
    best = await catalog.products(Home.RU, store, "store", OpenProductFilter())

    assert [item.supplier_id for item in chosen.items] == [pricey]
    assert [item.supplier_id for item in best.items] == [cheap]


async def test_a_store_never_reads_purchase_prices(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    _, store = await seed_store(homes)
    catalog = OpenCatalogService(homes.transactions)

    with pytest.raises(AppError) as refused:
        await catalog.prices(Home.RU, store, "store")

    own = await catalog.prices(Home.RU, supplier, "supplier")
    assert refused.value.code == "scope_denied"
    assert own[0][0].price == Decimal("74990")


async def test_a_foreign_cursor_is_a_422(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    catalog = OpenCatalogService(homes.transactions)

    with pytest.raises(AppError) as refused:
        await catalog.products(Home.RU, uuid.uuid4(), "store", OpenProductFilter(cursor="@@@"))

    assert refused.value.code == "invalid_cursor"


async def test_suppliers_are_a_keyset_page(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    catalog = OpenCatalogService(homes.transactions)

    first, _ = await catalog.suppliers(Home.RU, limit=1)

    assert len(first) == 1
    assert first[0].name == "Supplier"


async def test_the_route_checks_the_key_scope_and_answers_the_projection(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    user = uuid.uuid4()
    accounts = Accounts()
    accounts.add(supplier, AccountKind.SUPPLIER)
    ports = PortDirectory()
    ports.install(
        [
            PUBLIC_ACCOUNT_READER.bind(cast("PublicAccountReader", accounts)),
            OPEN_CATALOG.bind(OpenCatalogService(homes.transactions)),
        ]
    )
    keys = ApiKeys(homes.transactions)
    key = await keys.create(
        access(supplier, user, AccountKind.SUPPLIER), KeyDraft("ERP", [ApiScope.CATALOG_READ])
    )
    authenticator = ApiKeyAuthenticator(homes.transactions, ports)
    guard = OpenGuard(authenticator, ApiLogs(homes.transactions), Allow())
    app = build_probe_app(
        extra=(
            build_open_catalog_router(guard, ports),
            build_open_prices_router(guard, ports),
        )
    ).app

    assert key.secret is not None
    headers = {"authorization": f"Bearer {key.secret}"}
    async with client_of(app) as http:
        allowed = await http.get("/v1/open/catalog/products", headers=headers)
        denied = await http.get("/v1/open/prices", headers=headers)
        anonymous = await http.get("/v1/open/catalog/products")

    assert allowed.status_code == 200
    assert allowed.json()["items"][0]["sku"] == "APL-15"
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "scope_denied"
    assert anonymous.status_code == 401
