"""One account's trade under one lock: its prices, open requests and the sales they become.

A price change rewrites sales and requests of several slices, while a buyer places a request
and the store deletes a sale. Each of these transactions takes this lock before it reads or
writes a row, so none works from a price or a sale another one is replacing, and they never
wait for each other's rows in a different order. The lock ends with the transaction.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


async def lock_account_trade(session: AsyncSession, org_id: UUID) -> None:
    """Hold the account's trade until the transaction ends; a repeat in it costs nothing."""
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"trade:{org_id}", 0)))
    )
