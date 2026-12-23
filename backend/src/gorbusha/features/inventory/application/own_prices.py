"""Which goods keep a retail price of their own and which follow the store's markup."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.markup_row import read_markup
from gorbusha.features.inventory.domain.markup import own_price, retail_after_purchase
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import PurchaseLine


async def kept_price(
    session: AsyncSession, org_id: UUID, retail: Decimal | None, purchase: Decimal | None
) -> Decimal | None:
    """The retail price to store: none when the store's markup gives the same one."""
    return own_price(retail, purchase, await read_markup(session, org_id))


async def reprice_manual(
    session: AsyncSession, row: StoreProduct, old_purchase: Decimal | None
) -> None:
    """After an edit of a manual item: a new purchase price returns it to the markup."""
    if row.purchase_price != old_purchase:
        markup = await read_markup(session, row.org_id)
        row.retail_price = retail_after_purchase(row.retail_price, row.purchase_price, markup)
    else:
        row.retail_price = await kept_price(
            session, row.org_id, row.retail_price, row.purchase_price
        )


def cost_of(purchases: tuple[PurchaseLine, ...], product_id: UUID | None) -> Decimal | None:
    """The price of the bought good's latest delivery."""
    return next((line.price for line in reversed(purchases) if line.product_id == product_id), None)
