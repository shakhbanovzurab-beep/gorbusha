"""Rate limits, Retry-After and the request journal (G5.4)."""

import uuid
from datetime import timedelta
from typing import cast

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kv.rate_limits import RateDecision, RateLimit
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.authentication import ApiKeyAuthenticator
from gorbusha.features.api_access.application.keys import ApiKeys, KeyDraft
from gorbusha.features.api_access.application.logs import ApiLogs
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.channels.http.open_access import OpenGuard
from gorbusha.features.api_access.channels.http.open_reads import build_open_catalog_router
from gorbusha.features.api_access.domain.keys import ApiScope
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
    PublicAccountReader,
    Viewer,
)
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.catalog.test_market import row, seed_supplier
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Accounts:
    def __init__(self, org: uuid.UUID) -> None:
        self.org = org

    async def public_account(self, session: object, org_id: uuid.UUID) -> PublicAccount | None:
        del session
        if org_id != self.org:
            return None
        return PublicAccount(org_id, AccountKind.SUPPLIER, AccountStatus.ACTIVE, "Компания", "")


class Once:
    """The first request passes, the second is over the limit."""

    def __init__(self) -> None:
        self.calls = 0

    async def check(self, limit: RateLimit, subject: str) -> RateDecision:
        del limit, subject
        self.calls += 1
        if self.calls == 1:
            return RateDecision(allowed=True, remaining=59, retry_after=timedelta(0))
        return RateDecision(allowed=False, remaining=0, retry_after=timedelta(seconds=2))


async def test_the_second_call_is_limited_and_both_are_logged(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(homes, (row("Apple iPhone 15", "Apple", "74990", "APL-15", 12),))
    user = uuid.uuid4()
    accounts = Accounts(supplier)
    ports = PortDirectory()
    ports.install(
        [
            PUBLIC_ACCOUNT_READER.bind(cast("PublicAccountReader", accounts)),
            OPEN_CATALOG.bind(OpenCatalogService(homes.transactions)),
        ]
    )
    keys = ApiKeys(homes.transactions)
    key = await keys.create(
        ApiAccess(
            Home.RU,
            supplier,
            user,
            AccountKind.SUPPLIER,
            Viewer(user_id=user, account_id=supplier),
        ),
        KeyDraft("ERP", [ApiScope.CATALOG_READ]),
    )
    assert key.secret is not None
    logs = ApiLogs(homes.transactions)
    guard = OpenGuard(ApiKeyAuthenticator(homes.transactions, ports), logs, Once())
    app = build_probe_app(extra=(build_open_catalog_router(guard, ports),)).app
    headers = {"authorization": f"Bearer {key.secret}"}

    async with client_of(app) as http:
        first = await http.get("/v1/open/catalog/products", headers=headers)
        second = await http.get("/v1/open/catalog/products", headers=headers)

    access = ApiAccess(
        Home.RU,
        supplier,
        user,
        AccountKind.SUPPLIER,
        Viewer(user_id=user, account_id=supplier),
    )
    page = await logs.page(access)
    overview = await logs.overview(access)

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["retry-after"] == "2"
    assert [item.status for item in page.items] == [429, 200]
    assert page.items[0].error_code == "rate_limited"
    assert (page.requests, page.errors) == (2, 1)
    assert (overview.requests_24h, overview.errors_24h) == (2, 1)
    assert sum(overview.hourly) == 2
