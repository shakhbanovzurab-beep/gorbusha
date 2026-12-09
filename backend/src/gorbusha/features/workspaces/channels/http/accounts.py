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
from gorbusha.features.workspaces.application.team import (
    StoreProfilePatch,
    SupplierProfilePatch,
    Team,
)
from gorbusha.features.workspaces.channels.http.account_views import (
    AccountView,
    account_view,
)
from gorbusha.features.workspaces.channels.http.store_directory_routes import (
    store_directory_routes,
)
from gorbusha.features.workspaces.contracts import AccountFacts, AccountKind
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


class AccountNamePatch(BaseModel):
    """The account's visible name, shared by every screen and device."""

    name: str = Field(min_length=1, max_length=60)


class SupplierProfilePatchIn(BaseModel):
    """The supplier card contacts."""

    contact_name: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    telegram_username: str = Field(default="", max_length=128)


class StoreProfilePatchIn(BaseModel):
    """The store card: description, pavilion, contact and Telegram handle."""

    profile: str = Field(default="", max_length=300)
    address: str = Field(default="", max_length=300)
    contact_name: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    telegram_username: str = Field(default="", max_length=128)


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

    _profile_write_routes(router, team, ports)
    _avatar_write_routes(router, team, ports)


def _profile_write_routes(router: APIRouter, team: Team, ports: PortDirectory) -> None:
    """The account's name, public card and supplier minimum order."""
    person_dependency = bearer_principal(ports)

    @router.patch("/account")
    async def change_account_name(
        body: AccountNamePatch,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """Rename the account; every list reads the same live name."""
        account = await team.change_name(person, portal_role, body.name)
        return await _account_of(account, person, ports)

    @router.patch("/account/supplier")
    async def change_supplier_profile(
        body: SupplierProfilePatchIn,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """Save the supplier contacts a store reads in its directory."""
        account = await team.change_supplier_profile(
            person,
            portal_role,
            SupplierProfilePatch(
                contact_name=body.contact_name,
                phone=body.phone,
                telegram_username=body.telegram_username,
            ),
        )
        return await _account_of(account, person, ports)

    @router.patch("/account/store")
    async def change_store_profile(
        body: StoreProfilePatchIn,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """Save the store card a supplier reads in the directory."""
        account = await team.change_store_profile(
            person,
            portal_role,
            StoreProfilePatch(
                profile=body.profile,
                address=body.address,
                contact_name=body.contact_name,
                phone=body.phone,
                telegram_username=body.telegram_username,
            ),
        )
        return await _account_of(account, person, ports)

    @router.patch("/account/min-order")
    async def change_min_order(
        body: SupplierMinOrderPatch,
        person: Annotated[Principal, Depends(person_dependency)],
        portal_role: PortalRoleHeader = None,
    ) -> AccountView:
        """The supplier's head sets the least order the store may place."""
        account = await team.change_min_order(person, portal_role, body.min_order)
        return await _account_of(account, person, ports)


def _avatar_write_routes(router: APIRouter, team: Team, ports: PortDirectory) -> None:
    """The account avatar's upload and removal."""
    person_dependency = bearer_principal(ports)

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


async def _account_of(
    account: AccountFacts, person: Principal, ports: PortDirectory
) -> AccountView:
    """The account view with the avatar URL the current home serves."""
    avatars = ports.get(ACCOUNT_AVATARS)
    return account_view(account, await avatars.url(person.home, account.avatar_key))


async def _body(request: Request) -> bytes:
    """The request body, refused as soon as it grows past the avatar limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_AVATAR_BYTES:
            raise AppError("avatar_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    return bytes(data)
