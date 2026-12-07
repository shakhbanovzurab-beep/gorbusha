"""Order numbers from the shared sequence (G2.3)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def next_order_number(session: AsyncSession) -> str:
    """The next human-facing order number, unique across both sides."""
    value = await session.scalar(text("SELECT nextval('order_number_seq')"))
    return f"ЗК-{int(value):05d}"
