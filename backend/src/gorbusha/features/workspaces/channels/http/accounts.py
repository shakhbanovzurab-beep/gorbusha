"""The account-side HTTP routes: portal role, current account and team (G0.2/G0.5)."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageParameters
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.application.lifecycle import Lifecycle
from gorbusha.features.workspaces.application.portal import Portal
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.application.team import Team, TeamFacts
from gorbusha.features.workspaces.contracts import AccountFacts, AccountKind, AccountStatus
from gorbusha.features.workspaces.domain.accounts import JobTitle, Permission


class PortalAccessView(BaseModel):
    """The role the cabinet opens and the home of the first one."""

    role: str
    roles: list[str]
    home: str


class SupplierView(BaseModel):
    specialization: str
    description: str
    rating: float
    delivery_days: int
    min_order: int
    tags: list[str]
    directory_status: str


class StoreView(BaseModel):
    profile: str


class NewAccountBody(BaseModel):
    """A supplier or a store account the signed-in person creates."""

    kind: AccountKind
    name: str = Field(min_length=1, max_length=60)
    seats: int = Field(default=5, ge=1, le=5)


class NewAccountView(BaseModel):
    """The account just made; its mailbox is provisioned beside it."""

    account_id: UUID
    slug: str
    kind: AccountKind
    name: str


class AccountView(BaseModel):
    account_id: UUID
    kind: str
    status: str
    name: str
    legal_name: str
    city: str
    address: str
    contact_name: str
    phone: str
    email: str
    since: date | None
    plan_id: UUID | None
    supplier: SupplierView | None
    store: StoreView | None


class MemberView(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str | None
    job_title: str
    permissions: list[str]
    is_owner: bool
    is_you: bool


class PositionView(BaseModel):
    job_title: str
    permissions: list[str]


class TeamView(BaseModel):
    account: AccountView
    items: list[MemberView]
    positions: list[PositionView]


class PublicStoreOut(BaseModel):
    """One store in the public directory, without its private contacts."""

    id: UUID
    name: str
    city: str
    phone: str
    profile: str
    status: str
    registered_at: datetime | None


class PublicStorePageOut(BaseModel):
    """A page of the platform's stores."""

    items: list[PublicStoreOut]
    next_cursor: str | None


class JobTitlePatch(BaseModel):
    """A member's job title and, when the head overrides them, their rights."""

    job_title: JobTitle
    permissions: list[Permission] | None = None


class SupplierMinOrderPatch(BaseModel):
    """The least order a supplier accepts."""

    min_order: int = Field(ge=0, le=100_000_000)


class OwnershipTransfer(BaseModel):
    membership_id: UUID


def account_view(account: AccountFacts) -> AccountView:
    return AccountView(
        account_id=account.org_id,
        kind=account.kind.value,
        status=account.status.value,
        name=account.name,
        legal_name=account.legal_name,
        city=account.city,
        address=account.address,
        contact_name=account.contact_name,
        phone=account.phone,
        email=account.email,
        since=account.since,
        plan_id=account.plan_id,
        supplier=(
            SupplierView(
                specialization=account.supplier.specialization,
                description=account.supplier.description,
                rating=float(account.supplier.rating),
                delivery_days=account.supplier.delivery_days,
                min_order=account.supplier.min_order,
                tags=list(account.supplier.tags),
                directory_status=account.supplier.directory_status.value,
            )
            if account.supplier is not None
            else None
        ),
        store=StoreView(profile=account.store.profile) if account.store is not None else None,
    )


def team_view(facts: TeamFacts) -> TeamView:
    return TeamView(
        account=account_view(facts.account),
        items=[
            MemberView(
                membership_id=item.membership_id,
                user_id=item.user_id,
                full_name=item.full_name,
                email=item.email,
                job_title=item.job_title.value,
                permissions=sorted(permission.value for permission in item.permissions),
                is_owner=item.is_owner,
                is_you=item.is_you,
            )
            for item in facts.members
        ],
        positions=[
            PositionView(
                job_title=title.value,
                permissions=sorted(permission.value for permission in permissions),
            )
            for title, permissions in facts.positions
        ],
    )


PortalRoleHeader = Annotated[str | None, Header(alias="X-Portal-Role")]


def build_accounts_router(
    portal: Portal,
    team: Team,
    lifecycle: Lifecycle,
    directories: StoreDirectory,
    ports: PortDirectory,
) -> APIRouter:
    """The portal role, the current account, its team and the platform's stores."""
    router = APIRouter(prefix="/v1", tags=["accounts"])
    _account_read_routes(router, portal, team, ports)
    _store_directory_routes(router, directories, ports)
    _account_write_routes(router, lifecycle, team, ports)
    return router


def _account_read_routes(
    router: APIRouter, portal: Portal, team: Team, ports: PortDirectory
) -> None:
    person_dependency = bearer_principal(ports)

    @router.get("/access/role")
    async def access_role(
        person: Annotated[Principal, Depends(person_dependency)],
    ) -> PortalAccessView:
        """The roles of the person's active accounts; 403 when there is none."""
        access = await portal.access(person)
        return PortalAccessView(role=access.role, roles=list(access.roles), home=access.home)

    @router.get("/account")
    async def current_account(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """The account the current panel works in."""
        facts = await team.read(person, portal_role)
        return account_view(facts.account)

    @router.get("/account/team")
    async def account_team(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> TeamView:
        """The active members of the current account and the position matrix."""
        facts = await team.read(person, portal_role)
        return team_view(facts)


def _store_directory_routes(
    router: APIRouter, directories: StoreDirectory, ports: PortDirectory
) -> None:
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
                    status=item.status.value,
                    registered_at=item.registered_at,
                )
                for item in found.items
            ],
            next_cursor=found.next_cursor,
        )


def _account_write_routes(
    router: APIRouter, lifecycle: Lifecycle, team: Team, ports: PortDirectory
) -> None:
    person_dependency = bearer_principal(ports)

    @router.post("/accounts", status_code=201)
    async def create_account(
        person: Annotated[Principal, Depends(person_dependency)], body: NewAccountBody
    ) -> NewAccountView:
        """Create a supplier or store account with its owner and its mailbox."""
        created = await lifecycle.create(
            TenancyScope(person.home, person.user_id), body.name, body.seats, body.kind
        )
        return NewAccountView(
            account_id=created.org_id,
            slug=created.slug,
            kind=body.kind,
            name=body.name,
        )

    @router.patch("/account/min-order")
    async def change_min_order(
        body: SupplierMinOrderPatch,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """The supplier's head sets the least order the store may place."""
        return account_view(
            await team.change_min_order(person, portal_role, body.min_order)
        )

    @router.patch("/account/team/{membership_id}", status_code=204)
    async def change_job_title(
        membership_id: UUID,
        body: JobTitlePatch,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> None:
        """The head gives a member a new job title."""
        await team.change_title(
            person, portal_role, membership_id, body.job_title, body.permissions
        )

    @router.delete("/account/team/{membership_id}", status_code=204)
    async def remove_member(
        membership_id: UUID,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> None:
        """The head removes a member; the owner and themselves stay."""
        await team.remove(person, portal_role, membership_id)

    @router.post("/account/ownership/transfer", status_code=204)
    async def transfer_ownership(
        body: OwnershipTransfer,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> None:
        """The owner hands the account to an active member."""
        await team.transfer_ownership(person, portal_role, body.membership_id)
