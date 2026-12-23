"""Leo's catalogue schema read: allowlisted tables, columns and real sample rows (G1.6)."""

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.catalog.application.schema import CatalogSchema
from gorbusha.features.catalog.application.vendors import Vendors
from tests.features.catalog.catalog_seats import catalog_outbox
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


async def test_the_schema_lists_every_table_and_shows_one_table_s_rows(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    await Vendors(db.transactions, catalog_outbox()).create(store, "ООО Тест")

    schema = CatalogSchema(db.transactions)
    tables = await schema.read(store, None, 3)
    vendors = await schema.read(store, "vendors", 3)

    assert {"vendors", "product_offers", "price_lists"} <= {table.name for table in tables}
    assert all(table.sample is None for table in tables)
    [table] = vendors
    assert table.row_count == 1
    assert {"name", "org_id"} <= {column.name for column in table.columns}
    assert table.sample is not None
    assert table.sample[0]["name"] == "ООО Тест"


async def test_a_table_outside_the_allowlist_is_refused(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)

    with pytest.raises(AppError) as refused:
        await CatalogSchema(db.transactions).read(store, "pg_user", 3)

    assert refused.value.code == "table_not_allowed"
