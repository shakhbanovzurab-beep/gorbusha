"""The admin's account opening and password assignment (ADR 0095).

`POST /v1/admin/accounts` opens a supplier or a store; `POST /v1/admin/users/{id}/password`
gives a person a new password, since nobody resets one on their own.
"""

from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.access.accounts import AccountKind
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.application.admin_accounts import AccountOpening, AdminAccounts
from gorbusha.features.identity.application.passwords import Passwords
from gorbusha.features.identity.contracts import require_admin


class AccountOpenIn(BaseModel):
    """The login the admin hands over and the company the account opens."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["supplier", "store"]
    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=8, max_length=256)]
    full_name: Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]
    company_name: Annotated[str, Field(min_length=1, max_length=60, pattern=r"\S")]
    # Только для магазина: аккаунт закрыт, пока администратор не отметит оплату наличными.
    awaiting_payment: bool = False
    # Имя ящика до «@» на домене платформы; не задано — выводится из названия компании.
    mailbox: Annotated[
        str | None, Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    ] = None


class OpenedMailboxOut(BaseModel):
    """The account's mailbox right after opening: `ready`, or `failed` with the reason's code."""

    address: str | None
    status: Literal["ready", "failed"]
    error: str | None


class AccountOpenedOut(BaseModel):
    """The person and the account the admin just opened."""

    user_id: UUID
    account_id: UUID
    slug: str
    mailbox: OpenedMailboxOut | None


class PasswordAssignIn(BaseModel):
    """The new password the admin hands over."""

    model_config = ConfigDict(extra="forbid")

    password: Annotated[str, Field(min_length=8, max_length=256)]


def build_admin_accounts_router(
    accounts: AdminAccounts, passwords: Passwords, ports: PortDirectory
) -> APIRouter:
    """Opening an account and assigning a password, behind the admin's session."""
    router = APIRouter(
        prefix="/v1/admin", tags=["admin"], dependencies=[Depends(require_admin(ports))]
    )

    @router.post("/accounts", status_code=HTTPStatus.CREATED)
    async def open_account(body: AccountOpenIn) -> AccountOpenedOut:
        """Open a supplier or a store without an email code; the admin hands over the password."""
        opened = await accounts.open(
            AccountOpening(
                kind=AccountKind(body.kind), email=body.email, password=body.password,
                full_name=body.full_name, company_name=body.company_name,
                awaiting_payment=body.awaiting_payment,
                mailbox=body.mailbox.lower() if body.mailbox else None,
            )
        )  # fmt: skip
        box = opened.mailbox
        return AccountOpenedOut(
            user_id=opened.user_id, account_id=opened.account.account_id, slug=opened.account.slug,
            mailbox=OpenedMailboxOut(
                address=box.address, status="ready" if box.status == "ready" else "failed",
                error=box.error,
            ) if box else None,
        )  # fmt: skip

    @router.post("/users/{user_id}/password", status_code=HTTPStatus.NO_CONTENT)
    async def assign_password(user_id: UUID, body: PasswordAssignIn) -> None:
        """Give the person a new password; every session of theirs ends."""
        await passwords.assign(user_id, body.password)

    return router
