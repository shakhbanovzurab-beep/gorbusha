"""The public store directory of the supplier cabinet (`GET /v1/accounts/stores`)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from gorbusha.core.pagination.page import PageParameters
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.contracts import AccountStatus


class PublicStoreOut(BaseModel):
    """One store of the public directory."""

    id: UUID
    name: str
    city: str
    phone: str
    profile: str
    address: str
    contact_name: str
    telegram_username: str
    status: str
    registered_at: datetime | None
    avatar_url: str | None


class PublicStorePageOut(BaseModel):
    """One page of the public store directory."""

    items: list[PublicStoreOut]
    next_cursor: str | None


def store_directory_routes(
    router: APIRouter, directories: StoreDirectory, ports: PortDirectory
) -> None:
    """Every store of the person's data home, for the supplier directory."""
    person_dependency = bearer_principal(ports)

    @router.get("/stores")
    async def list_stores(
        person: Annotated[Principal, Depends(person_dependency)],
        page: PageParameters,
        query: Annotated[str | None, Query(max_length=120)] = None,
        city: Annotated[str | None, Query(max_length=120)] = None,
        status: AccountStatus | None = None,
    ) -> PublicStorePageOut:
        """Every store of the person's data home, for the supplier directory."""
        found = await directories.page(person.home, page, query=query, city=city, status=status)
        return PublicStorePageOut(
            items=[
                PublicStoreOut(
                    id=item.org_id,
                    name=item.name,
                    city=item.city,
                    phone=item.phone,
                    profile=item.profile,
                    address=item.address,
                    contact_name=item.contact_name,
                    telegram_username=item.telegram_username,
                    status=item.status.value,
                    registered_at=item.registered_at,
                    avatar_url=item.avatar_url,
                )
                for item in found.items
            ],
            next_cursor=found.next_cursor,
        )
