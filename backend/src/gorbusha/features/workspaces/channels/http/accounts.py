"""The account-side HTTP routes: portal role, current account and team (G0.2/G0.5)."""

from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from starlette.requests import Request

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.media.avatars import MAX_AVATAR_BYTES
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.workspaces.application.lifecycle import Lifecycle
from gorbusha.features.workspaces.application.portal import Portal
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.channels.http.account_views import (
    AccountView,
    TeamView,
    account_view,
    team_view,
)
from gorbusha.features.workspaces.channels.http.store_directory_routes import (
    store_directory_routes,
)
from gorbusha.features.workspaces.contracts import AccountKind
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_AVATARS
from gorbusha.features.workspaces.domain.accounts import JobTitle, Permission


class PortalAccessView(BaseModel):
    """The role the cabinet opens and the home of the first one."""

    role: str
    roles: list[str]
    home: str


class NewAccountBody(BaseModel):
    """A store account the signed-in person creates; a supplier is opened by the operator."""

    kind: Literal["store"]
    name: str = Field(min_length=1, max_length=60)
    seats: int = Field(default=5, ge=1, le=5)


class NewAccountView(BaseModel):
    """The account just made; its mailbox is provisioned beside it."""

    account_id: UUID
    slug: str
    kind: Literal["store"]
    name: str


class JobTitlePatch(BaseModel):
    """A member's job title and, when the head overrides them, their rights."""

    job_title: JobTitle
    permissions: list[Permission] | None = None


class SupplierMinOrderPatch(BaseModel):
    """The least order a supplier accepts."""

    min_order: int = Field(ge=0, le=100_000_000)


class ToolModulesView(BaseModel):
    """The account's work-tool switches; a missing tool is on."""

    modules: dict[str, bool]


class ToolModulesPatch(BaseModel):
    """The full set of switches to store."""

    modules: dict[str, bool]


class OwnershipTransfer(BaseModel):
    membership_id: UUID


PortalRoleHeader = Annotated[str | None, Header(alias="X-Portal-Role")]


AVATAR_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            media: {"schema": {"type": "string", "format": "binary"}}
            for media in ("image/png", "image/jpeg", "image/webp")
        },
    }
}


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
    store_directory_routes(router, directories, ports)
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
        avatars = ports.get(ACCOUNT_AVATARS)
        return account_view(facts.account, await avatars.url(person.home, facts.account.avatar_key))

    @router.get("/account/team")
    async def account_team(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> TeamView:
        """The active members of the current account and the position matrix."""
        facts = await team.read(person, portal_role)
        avatars = ports.get(ACCOUNT_AVATARS)
        return team_view(facts, await avatars.url(person.home, facts.account.avatar_key))

    @router.get("/account/tools")
    async def read_tool_modules(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> ToolModulesView:
        """The work tools switched off for the account, on every device."""
        return ToolModulesView(modules=await team.tool_modules(person, portal_role))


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
            TenancyScope(person.home, person.user_id), body.name, body.seats, AccountKind(body.kind)
        )
        return NewAccountView(
            account_id=created.org_id,
            slug=created.slug,
            kind=body.kind,
            name=body.name,
        )

    @router.put("/account/tools")
    async def change_tool_modules(
        body: ToolModulesPatch,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> ToolModulesView:
        """Store the account's tool switches for every device and member."""
        return ToolModulesView(
            modules=await team.set_tool_modules(person, portal_role, body.modules)
        )

    @router.patch("/account/min-order")
    async def change_min_order(
        body: SupplierMinOrderPatch,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """The supplier's head sets the least order the store may place."""
        account = await team.change_min_order(person, portal_role, body.min_order)
        avatars = ports.get(ACCOUNT_AVATARS)
        return account_view(account, await avatars.url(person.home, account.avatar_key))

    @router.put("/account/avatar", openapi_extra=AVATAR_BODY)
    async def set_account_avatar(
        request: Request,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """Replace the account's avatar with the image in the body."""
        facts = await team.read(person, portal_role)
        avatars = ports.get(ACCOUNT_AVATARS)
        url = await avatars.set(
            person.home, facts.account.org_id, person.user_id, await _body(request)
        )
        return account_view(facts.account, url)

    @router.delete("/account/avatar")
    async def remove_account_avatar(
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """Remove the account's avatar."""
        facts = await team.read(person, portal_role)
        avatars = ports.get(ACCOUNT_AVATARS)
        await avatars.clear(person.home, facts.account.org_id, person.user_id)
        return account_view(facts.account)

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


async def _body(request: Request) -> bytes:
    """The request body, refused as soon as it grows past the avatar limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_AVATAR_BYTES:
            raise AppError("avatar_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    return bytes(data)
