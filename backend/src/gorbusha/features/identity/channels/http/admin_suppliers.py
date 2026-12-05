"""The operator's supplier creation: `POST /v1/admin/suppliers` (ADR 0085)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.application.admin_suppliers import AdminSuppliers
from gorbusha.features.identity.contracts import require_admin


class SupplierCreateIn(BaseModel):
    """The login the operator gives the supplier and the company it opens."""

    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=8, max_length=256)]
    full_name: Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]
    company_name: Annotated[str, Field(min_length=1, max_length=60, pattern=r"\S")]
    home: Literal["ru", "eu"] = "ru"


class SupplierCreatedOut(BaseModel):
    """The account the operator just opened."""

    account_id: UUID
    slug: str


def build_admin_suppliers_router(suppliers: AdminSuppliers, ports: PortDirectory) -> APIRouter:
    """One operator action: a verified supplier login, an active account and its mailbox."""
    router = APIRouter(
        prefix="/v1/admin/suppliers",
        tags=["admin"],
        dependencies=[Depends(require_admin(ports))],
    )

    @router.post("", status_code=201)
    async def create_supplier(body: SupplierCreateIn) -> SupplierCreatedOut:
        """Create a supplier account without an email code; the operator hands over the password."""
        created = await suppliers.create(
            Home(body.home),
            body.email,
            body.password,
            body.full_name,
            body.company_name,
        )
        return SupplierCreatedOut(account_id=created.account_id, slug=created.slug)

    return router
