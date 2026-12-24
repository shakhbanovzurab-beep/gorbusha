"""Remembering which of the supplier's own groups every imported product is in (ADR 0128)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.application.product_matching import ResolvedRow
from gorbusha.features.catalog.domain.supplier_groups import SupplierGroup
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from gorbusha.features.catalog.infrastructure.supplier_group_records import CatalogSupplierGroup

BATCH: Final = 1000
type GroupKey = tuple[str, str]


async def file_products(
    session: AsyncSession, org_id: UUID, resolved: Sequence[ResolvedRow], now: datetime
) -> None:
    """Store the groups the rows name and put their products in them.

    The latest file speaks for a product; a file that names no groups changes nothing.
    """
    wanted = {item.product_id: item.row.group for item in resolved if item.row.group is not None}
    if not wanted:
        return
    ids = await _store(session, org_id, tuple(dict.fromkeys(wanted.values())), now)
    members: dict[UUID, list[UUID]] = {}
    for product_id, group in wanted.items():
        members.setdefault(ids[_key(group)], []).append(product_id)
    for group_id, products in members.items():
        await session.execute(
            update(CatalogProduct)
            .where(
                CatalogProduct.org_id == org_id,
                CatalogProduct.id.in_(products),
                CatalogProduct.supplier_group_id.is_distinct_from(group_id),
            )
            .values(supplier_group_id=group_id)
        )


async def _store(
    session: AsyncSession, org_id: UUID, groups: Sequence[SupplierGroup], now: datetime
) -> dict[GroupKey, UUID]:
    """The ids of the groups; a renamed or moved one keeps its id and takes the new path."""
    rows = {
        _key(group): {
            "id": new_id(),
            "org_id": org_id,
            "source": group.source.value,
            "external_id": group.external_id,
            "path": list(group.path),
            "updated_at": now,
        }
        for group in groups
    }
    values = list(rows.values())
    for start in range(0, len(values), BATCH):
        statement = insert(CatalogSupplierGroup).values(values[start : start + BATCH])
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["org_id", "source", "external_id"],
                set_={"path": statement.excluded.path, "updated_at": statement.excluded.updated_at},
                where=CatalogSupplierGroup.path.is_distinct_from(statement.excluded.path),
            )
        )
    found = await session.execute(
        select(
            CatalogSupplierGroup.source, CatalogSupplierGroup.external_id, CatalogSupplierGroup.id
        ).where(
            CatalogSupplierGroup.org_id == org_id,
            tuple_(CatalogSupplierGroup.source, CatalogSupplierGroup.external_id).in_(list(rows)),
        )
    )
    return {(source, external_id): group_id for source, external_id, group_id in found}


def _key(group: SupplierGroup) -> GroupKey:
    return group.source.value, group.external_id
