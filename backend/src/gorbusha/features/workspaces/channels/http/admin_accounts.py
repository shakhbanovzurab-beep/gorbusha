"""The operator's account-level actions: payment received, block, unblock (GB-D9, ADR 0123)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import require_admin
from gorbusha.features.workspaces.application.admin_accounts import AdminAccounts


class AccountActionReason(BaseModel):
    """Why the operator acts, as a code the audit log keeps."""

    model_config = ConfigDict(extra="forbid")

    reason_code: Annotated[str, Field(pattern=r"^[a-z0-9_.:-]{1,64}$")]


def build_admin_accounts_router(accounts: AdminAccounts, ports: PortDirectory) -> APIRouter:
    """Open, freeze and return one account without touching the person's other account."""
    router = APIRouter(
        prefix="/v1/admin/accounts", tags=["admin"], dependencies=[Depends(require_admin(ports))]
    )

    @router.post("/{account_id}/payment-received", status_code=204)
    async def confirm_account_payment(account_id: UUID) -> None:
        """Open an account that awaited its payment, taken in cash; a repeat changes nothing."""
        await accounts.confirm_payment(account_id)

    @router.post("/{account_id}/block", status_code=204)
    async def block_account(account_id: UUID, body: AccountActionReason) -> None:
        """Freeze the account's marketplace access; its members lose the portal for it."""
        await accounts.block(account_id, body.reason_code)

    @router.post("/{account_id}/unblock", status_code=204)
    async def unblock_account(account_id: UUID, body: AccountActionReason) -> None:
        """Return a frozen account; a repeat or an unknown account is answered as usual."""
        await accounts.unblock(account_id, body.reason_code)

    return router
