"""Leo's catalogue schema read: allowlisted tables, columns and real sample rows (G1.6)."""

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.features.catalog.application.schema import CatalogSchema
from gorbusha.features.catalog.application.vendors import Vendors
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


async def test_the_schema_lists_every_table_and_shows_one_table_s_rows(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    await Vendors(homes.transactions).create(Home.RU, store, "ООО Тест")

    schema = CatalogSchema(homes.transactions)
    tables = await schema.read(Home.RU, store, None, 3)
    vendors = await schema.read(Home.RU, store, "vendors", 3)

    assert {"vendors", "product_offers", "price_lists"} <= {table.name for table in tables}
    assert all(table.sample is None for table in tables)
    [table] = vendors
    assert table.row_count == 1
    assert {"name", "org_id"} <= {column.name for column in table.columns}
    assert table.sample is not None
    assert table.sample[0]["name"] == "ООО Тест"


async def test_a_table_outside_the_allowlist_is_refused(homes: DatabaseAccess) -> None:
    store, _, _ = await seed(homes)

    with pytest.raises(AppError) as refused:
        await CatalogSchema(homes.transactions).read(Home.RU, store, "pg_user", 3)

    assert refused.value.code == "table_not_allowed"
