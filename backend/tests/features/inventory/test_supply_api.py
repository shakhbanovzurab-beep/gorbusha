"""`/v1/store/supply` over HTTP: who may call it, what it refuses and what it answers (ADR 0125)."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from decimal import Decimal
from http import HTTPStatus

import httpx
import pytest
import pytest_asyncio

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import AUTHENTICATOR
from gorbusha.features.inventory.application.supply_shelf import SupplyShelf
from gorbusha.features.inventory.channels.http.supply import build_supply_router
from gorbusha.features.inventory.channels.http.supply_shelf import build_supply_shelf_router
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import Organization
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.billing.people_bench import BearerOfTheTest, bearer
from tests.features.inventory.test_products import category_service
from tests.features.shop_bot.supply_world import OnDemand, open_on_demand, whale
from tests.harness.database_access import DatabaseAccess

ROOT = "/v1/store/supply"
SHELF = f"{ROOT}/categories"
ROUTES = (
    ("GET", ROOT, None),
    ("PATCH", ROOT, {"scope": "all"}),
    ("GET", f"{ROOT}/goods", None),
    ("POST", f"{ROOT}/goods/decisions", {"skus": ["GB-0123456789AB"], "included": True}),
    ("GET", f"{ROOT}/needs", None),
    ("GET", SHELF, None),
    ("POST", f"{SHELF}/moves", {"skus": ["GB-0123456789AB"]}),
)


@dataclass(frozen=True, slots=True)
class SupplyApi:
    """The routes over one store's broadcast, and the heads of its accounts."""

    http: httpx.AsyncClient
    world: OnDemand
    supplier: uuid.UUID

    async def head(self, account: uuid.UUID) -> dict[str, str]:
        """The sign-in header of the account's head."""
        scope = TenancyScope(org_id=account)
        async with self.world.db.transactions.begin(scope, read_only=True) as session:
            found = await session.get(Organization, account)
        assert found is not None
        assert found.created_by is not None
        return bearer(found.created_by)


@pytest_asyncio.fixture
async def api(db: DatabaseAccess) -> AsyncIterator[SupplyApi]:
    """The supply routes with real accounts, goods and purchases behind them."""
    supplier = await whale(db, 100_000, 10)
    world = await open_on_demand(db)
    # Маршрутам порты нужны только для входа и аккаунта; у службы они свои.
    ports = PortDirectory()
    ports.install([AUTHENTICATOR.bind(BearerOfTheTest()), ACCOUNT_READER.bind(AccountDirectory())])
    router = build_supply_router(world.desk, world.needs_reader, db.transactions, ports)
    shelf = SupplyShelf(db.transactions, world.trade.ports)
    shelf_router = build_supply_shelf_router(shelf, db.transactions, ports)
    async with client_of(build_probe_app(extra=(router, shelf_router)).app) as http:
        yield SupplyApi(http, world, supplier)


@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
async def test_only_a_signed_in_store_reaches_the_routes(
    api: SupplyApi, method: str, path: str, body: dict[str, object] | None
) -> None:
    anonymous = await api.http.request(method, path, json=body)
    assert anonymous.status_code == HTTPStatus.UNAUTHORIZED
    supplier = await api.http.request(method, path, json=body, headers=await api.head(api.supplier))
    assert supplier.status_code == HTTPStatus.FORBIDDEN
    assert supplier.json()["error"]["code"] == "store_only"


async def test_the_store_reads_a_good_and_gives_it_a_price(api: SupplyApi) -> None:
    head = await api.head(api.world.store)
    overview = (await api.http.get(ROOT, headers=head)).json()
    assert (overview["enabled"], overview["goods"], overview["broadcast"]) == (True, 1, 1)

    good = (await api.http.get(f"{ROOT}/goods", headers=head)).json()["items"][0]
    assert (good["country"], good["offers"][0]["available"]) == ("IT", 10)
    decided = await api.http.post(
        f"{ROOT}/goods/decisions",
        json={"skus": [good["sku"]], "price": {"retail_price": "125000"}},
        headers=head,
    )
    assert (decided.status_code, decided.json()) == (HTTPStatus.OK, {"updated": 1})
    assert (await api.world.only()).retail_price == Decimal(125_000)


async def test_a_paid_sale_is_listed_as_a_need(api: SupplyApi) -> None:
    head = await api.head(api.world.store)
    await api.world.sell_paid((await api.world.only()).sku)

    needs = (await api.http.get(f"{ROOT}/needs", headers=head)).json()

    assert [(item["quantity"], item["missing"]) for item in needs["items"]] == [(1, 0)]
    assert needs["items"][0]["lines"][0]["supplier_id"] == str(api.supplier)
    assert Decimal(needs["total"]) == Decimal(100_000)


@pytest.mark.parametrize(
    "body",
    [
        {"included": True},
        {"skus": ["GB-0123456789AB"], "matching": {}, "included": True},
        {"skus": ["not-a-sku"], "included": True},
        {
            "skus": ["GB-0123456789AB"],
            "price": {"markup_percent": "5", "retail_price": "100"},
        },
        {"skus": ["GB-0123456789AB"], "price": {"retail_price": "-1"}},
    ],
)
async def test_an_ambiguous_decision_is_refused(api: SupplyApi, body: dict[str, object]) -> None:
    head = await api.head(api.world.store)
    refused = await api.http.post(f"{ROOT}/goods/decisions", json=body, headers=head)
    assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def test_a_store_with_the_tool_off_changes_nothing(api: SupplyApi) -> None:
    head = await api.head(api.world.store)
    sku = (await api.world.only()).sku
    await api.world.switch(on=False)

    patched = await api.http.patch(ROOT, json={"scope": "selected"}, headers=head)
    decided = await api.http.post(
        f"{ROOT}/goods/decisions", json={"skus": [sku], "included": False}, headers=head
    )

    for refused in (patched, decided):
        assert refused.status_code == HTTPStatus.CONFLICT
        assert refused.json()["error"]["code"] == "store_supply_off"
    assert (await api.http.get(ROOT, headers=head)).json()["enabled"] is False


async def test_the_store_files_a_model_into_its_category(api: SupplyApi) -> None:
    head = await api.head(api.world.store)
    chosen = await category_service(api.world.db).create(api.world.store, "Витрина")
    page = (await api.http.get(SHELF, headers=head)).json()
    (model,) = page["items"]
    assert (model["unplaced"], model["categories"], page["unplaced_goods"]) == (True, [""], 1)

    moved = await api.http.post(
        f"{SHELF}/moves",
        json={"subjects": [model["subject"]], "category_id": str(chosen.id)},
        headers=head,
    )
    assert (moved.status_code, moved.json()) == (HTTPStatus.OK, {"updated": 1})
    after = (await api.http.get(SHELF, params={"unplaced": True}, headers=head)).json()
    assert (after["items"], after["placed_goods"]) == ([], 1)
    assert (await api.world.only()).category == "Витрина"


@pytest.mark.parametrize(
    "body",
    [
        {"category_id": None},
        {"skus": ["GB-0123456789AB"], "subjects": ["model:phone"]},
        {"subjects": ["everything"]},
        {"subjects": ["model:phone"], "automatic": True, "category_id": str(uuid.uuid4())},
    ],
)
async def test_an_ambiguous_move_is_refused(api: SupplyApi, body: dict[str, object]) -> None:
    head = await api.head(api.world.store)
    refused = await api.http.post(f"{SHELF}/moves", json=body, headers=head)
    assert refused.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
