"""The platform's store directory for suppliers (owner's rule, 2026-11-26).

Every supplier sees every store of its data home. The read goes through the public
SECURITY DEFINER function, so only public fields leave the tenant. Search, the status and
city filters and cursor pagination are applied here; the directory is small (thousands of
stores), so one public read serves a page.
"""

from dataclasses import dataclass, replace
from uuid import UUID

from pydantic import BaseModel

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts.avatars import AVATAR_URLS
from gorbusha.features.workspaces.contracts import (
    STORE_DIRECTORY_READER,
    AccountStatus,
    PublicStore,
)
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_OWNERS


class StorePosition(BaseModel):
    """The sort key of the last store a page returned."""

    name: str
    id: UUID


STORE_CODEC = CursorCodec("workspaces.stores", StorePosition)


@dataclass(frozen=True, slots=True)
class StorePage:
    """One page of the public store directory."""

    items: tuple[PublicStore, ...]
    next_cursor: str | None


class StoreDirectory:
    """The public store directory of one data home."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def page(
        self,
        home: Home,
        request: PageRequest,
        *,
        query: str | None = None,
        city: str | None = None,
        status: AccountStatus | None = None,
    ) -> StorePage:
        """A page of stores, filtered by the directory's search and facets."""
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            found = await self._ports.get(STORE_DIRECTORY_READER).public_stores(session)
            owners = await self._ports.get(ACCOUNT_OWNERS).owners(
                session, [item.org_id for item in found]
            )
        avatars = await self._ports.get(AVATAR_URLS).avatar_urls(home, tuple(owners.values()))
        found = tuple(
            replace(
                item, avatar_url=avatars.get(owners[item.org_id]) if item.org_id in owners else None
            )
            for item in found
        )
        stores = sorted(
            (item for item in found if _matches(item, query, city, status)),
            key=_position,
        )
        if request.cursor is not None:
            after = STORE_CODEC.decode(request.cursor)
            stores = [item for item in stores if _position(item) > (after.name, after.id)]
        shown = stores[: request.limit]
        more = len(stores) > request.limit
        next_cursor = (
            STORE_CODEC.encode(StorePosition(name=_position(shown[-1])[0], id=shown[-1].org_id))
            if more
            else None
        )
        return StorePage(tuple(shown), next_cursor)


def _position(store: PublicStore) -> tuple[str, UUID]:
    """The case-folded name and the id: the directory's stable sort key."""
    return store.name.casefold(), store.org_id


def _matches(
    store: PublicStore,
    query: str | None,
    city: str | None,
    status: AccountStatus | None,
) -> bool:
    """Whether the store passes the search and the two facets."""
    if status is not None and store.status is not status:
        return False
    if city is not None and store.city.casefold() != city.casefold():
        return False
    needle = "" if query is None else query.strip().casefold()
    if not needle:
        return True
    haystack = " ".join((store.name, store.city, store.phone, store.profile)).casefold()
    return needle in haystack
