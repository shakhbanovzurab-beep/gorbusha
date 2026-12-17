"""The public store directory of the supplier cabinet (`GET /v1/stores`)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.pagination.page import PageParameters
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.contracts import AccountKind, AccountStatus
from gorbusha.features.workspaces.domain.accounts import Permission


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
    router: APIRouter, directories: StoreDirectory, team: Team, ports: PortDirectory
) -> None:
    """Every store of the platform, for the supplier directory only."""
    person_dependency = bearer_principal(ports)
    portal_role_header = Annotated[str | None, Header(alias="X-Portal-Role")]

    async def supplier(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: portal_role_header = None,
    ) -> Principal:
        membership = await team.require(person, portal_role, Permission.CABINET)
        if membership.kind is not AccountKind.SUPPLIER:
            raise AppError("supplier_only", HTTPStatus.FORBIDDEN)
        return person

    @router.get("/stores")
    async def list_stores(
        person: Annotated[Principal, Depends(supplier)],
        page: PageParameters,
        query: Annotated[str | None, Query(max_length=120)] = None,
        city: Annotated[str | None, Query(max_length=120)] = None,
        status: AccountStatus | None = None,
    ) -> PublicStorePageOut:
        """Every store of the platform, for the supplier directory."""
        del person
        found = await directories.page(page, query=query, city=city, status=status)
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
