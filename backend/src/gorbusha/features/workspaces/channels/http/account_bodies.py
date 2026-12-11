"""Request and response bodies of the account-side routes (G0.2/G0.5)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.features.workspaces.domain.accounts import JobTitle, Permission


class PortalAccessView(BaseModel):
    """The role the cabinet opens and the start page of the first one."""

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
