"""Functions with their owner's rights cannot be led astray by the caller's temporary objects."""

import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from tests.harness.database_access import DatabaseAccess

# Без pg_temp в списке PostgreSQL ищет временные таблицы первыми, раньше public.
UNSAFE = sa.text(
    """
    SELECT function.proname FROM pg_proc AS function
    JOIN pg_namespace AS schema ON schema.oid = function.pronamespace
    WHERE function.prosecdef AND schema.nspname = 'public' AND NOT EXISTS (
        SELECT FROM unnest(function.proconfig) AS setting
        WHERE setting LIKE 'search_path=%, pg_temp'
    )
    ORDER BY function.proname
    """
)
SHADOW = (
    "CREATE TEMP VIEW rooms AS SELECT gen_random_uuid() AS id, gen_random_uuid() AS owner_id, "
    "gen_random_uuid() AS org_id, 'guess'::text AS invite_token",
    "GRANT SELECT ON pg_temp.rooms TO PUBLIC",
)


async def test_every_such_function_searches_temporary_objects_last(db: DatabaseAccess) -> None:
    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        assert list(await session.scalars(UNSAFE)) == []


async def test_a_temporary_view_does_not_stand_in_for_a_real_table(db: DatabaseAccess) -> None:
    async with db.transactions.begin(TenancyScope()) as session:
        for statement in SHADOW:
            await session.execute(sa.text(statement))
        found = await session.execute(sa.text("SELECT * FROM meetings_room_by_token('guess')"))
        assert found.all() == []
        await session.rollback()
