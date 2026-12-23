"""Leo answers who the suppliers are: a store's directory with terms, a supplier's vendors."""

import uuid

from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.channels.agent_suppliers import SuppliersArgs, suppliers_tool
from gorbusha.features.workspaces.infrastructure.organization_records import SupplierProfile
from tests.features.analytics.query_bench import context, ports
from tests.features.catalog.catalog_seats import catalog_outbox
from tests.features.orders.test_send import SUPPLIER_NAMES, seed
from tests.harness.database_access import DatabaseAccess


async def test_a_store_reads_a_supplier_s_terms_and_contact(db: DatabaseAccess) -> None:
    store, user, offers = await seed(db)
    first = offers[0][0]
    async with db.transactions.begin(TenancyScope(uuid.uuid4(), first)) as session:
        await session.merge(
            SupplierProfile(org_id=first, min_order=20_000, telegram_username="first_opt")
        )
    tool = suppliers_tool(db.transactions, ports(), MarketReads(db.transactions))

    one = await tool.run(SuppliersArgs(query=SUPPLIER_NAMES[0].upper()), context(store, user))
    every = await tool.run(SuppliersArgs(limit=1), context(store, user))

    assert one.output is not None
    (found,) = one.output.suppliers
    assert (found.name, found.phone) == (SUPPLIER_NAMES[0], "+7 900 000-00-00")
    assert (found.min_order, found.telegram, found.contact_name) == (
        20_000,
        "first_opt",
        SUPPLIER_NAMES[0],
    )
    assert found.products == 1
    assert every.output is not None
    assert (len(every.output.suppliers), every.output.more) == (1, True)


async def test_a_supplier_reads_its_vendors_and_nobody_reads_without_an_account(
    db: DatabaseAccess,
) -> None:
    _store, user, offers = await seed(db)
    supplier = offers[0][0]
    await Vendors(db.transactions, catalog_outbox()).create(supplier, "Upstream Trade")
    tool = suppliers_tool(db.transactions, ports(), MarketReads(db.transactions))

    own = await tool.run(SuppliersArgs(query="upstream"), context(supplier, uuid.uuid4()))
    stranger = await tool.run(SuppliersArgs(), context(uuid.uuid4(), user))

    assert own.output is not None
    (vendor,) = own.output.suppliers
    assert (vendor.name, vendor.phone, vendor.min_order) == ("Upstream Trade", None, None)
    assert stranger.error is not None
    assert stranger.error.code is ToolErrorCode.NOT_FOUND
