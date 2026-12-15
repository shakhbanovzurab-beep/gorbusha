"""The administrator's Leo blocks and returns a company's account (ADR 0098 LO-D6).

Blocking freezes one account's marketplace access — its members lose the portal for it — and
returning gives it back; the person's other account stays as it is. Both are the admin panel's
operations: each waits for the operator's approval on a card naming the company, and writes the
workspace's audit row with its reason code, as the panel does.
"""

from datetime import timedelta
from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.agent_tools.operator import operator_wording
from gorbusha.core.agent_tools.previews import PreviewWording
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.operator_writes import Act, Describe, OperatorWrite, Planned
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.admin_accounts import AdminAccounts
from gorbusha.features.workspaces.infrastructure.organization_records import Organization

REASON: Final = r"^[a-z0-9_.:-]{1,64}$"
BLOCK: Final = "block"
UNBLOCK: Final = "unblock"


class AccountAct(BaseModel):
    model_config = {"extra": "forbid"}

    account_id: UUID = Field(description="The supplier's or store's account.")
    reason_code: Annotated[str, Field(pattern=REASON)] = Field(
        description="Why, as a short code for the audit log, e.g. unpaid or fraud."
    )


class AccountActed(BaseModel):
    account_id: UUID = Field(description="The account.")
    action: str = Field(description="block or unblock, as done.")


BLOCK_WORDING: Final = operator_wording("agent.admin.block_account", {
    "en": "Block an account", "ru": "Заблокировать аккаунт", "de": "Konto sperren",
    "fr": "Bloquer un compte", "es": "Bloquear una cuenta", "it": "Blocca un account",
    "pt-BR": "Bloquear uma conta", "nl": "Account blokkeren", "tr": "Hesabı engelle",
    "ar": "حظر حساب", "hi": "खाता ब्लॉक करें", "id": "Blokir akun", "ja": "アカウントをブロック",
    "ko": "계정 차단", "vi": "Chặn tài khoản", "zh-Hant": "封鎖帳戶",
})  # fmt: skip
UNBLOCK_WORDING: Final = operator_wording("agent.admin.unblock_account", {
    "en": "Return an account", "ru": "Вернуть аккаунт", "de": "Konto entsperren",
    "fr": "Débloquer un compte", "es": "Desbloquear una cuenta", "it": "Sblocca un account",
    "pt-BR": "Desbloquear uma conta", "nl": "Account deblokkeren", "tr": "Hesabın engelini kaldır",
    "ar": "إلغاء حظر حساب", "hi": "खाता अनब्लॉक करें", "id": "Buka blokir akun",
    "ja": "アカウントのブロックを解除", "ko": "계정 차단 해제", "vi": "Bỏ chặn tài khoản",
    "zh-Hant": "解除封鎖帳戶",
})  # fmt: skip


def _account_write(
    name: str, description: str, wording: PreviewWording
) -> ToolSpec[AccountAct, AccountActed]:
    return ToolSpec(
        name=name, toolset="moderation", description=description, input=AccountAct,
        output=AccountActed, effect=ToolEffect.WRITE, reversibility=Reversibility.COMPENSABLE,
        result_budget=300, timeout=timedelta(seconds=30), previews=(wording,), operator=True,
        mcp=False,
    )  # fmt: skip


BLOCK_ACCOUNT: Final = _account_write(
    "admin.block_account",
    "Block a supplier's or store's account: its marketplace access freezes and its members "
    "lose the portal for it. Waits for the operator's approval.",
    BLOCK_WORDING,
)
UNBLOCK_ACCOUNT: Final = _account_write(
    "admin.unblock_account",
    "Return a blocked account to the marketplace. Waits for the operator's approval.",
    UNBLOCK_WORDING,
)
ADMIN_ACCOUNT_TOOLS: Final = (BLOCK_ACCOUNT, UNBLOCK_ACCOUNT)


class _Accounts:
    def __init__(self, transactions: Transactions, accounts: AdminAccounts) -> None:
        self._transactions, self._accounts = transactions, accounts

    def steps(self, action: str) -> tuple[Describe[AccountAct], Act[AccountActed]]:
        async def describe(arguments: AccountAct) -> Planned | ToolError:
            account_id = arguments.account_id
            scope = TenancyScope(org_id=account_id)
            async with self._transactions.begin(scope, read_only=True) as session:
                account = await session.get(Organization, account_id)
            if account is None:
                return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "account_id"})
            return Planned(
                (str(account_id),), f"{account.name} ({account.kind})", arguments.reason_code,
                {"account_id": str(account_id), "reason": arguments.reason_code},
            )  # fmt: skip

        async def act(data: dict[str, JsonValue]) -> AccountActed:
            account_id, reason = UUID(str(data["account_id"])), str(data["reason"])
            if action == BLOCK:
                await self._accounts.block(account_id, reason)
            else:
                await self._accounts.unblock(account_id, reason)
            return AccountActed(account_id=account_id, action=action)

        return describe, act


def admin_account_tools(
    transactions: Transactions, accounts: AdminAccounts, items: ActionItems
) -> tuple[AgentTool, ...]:
    """The operator's block and unblock of an account, on cards."""
    bound, ledger = _Accounts(transactions, accounts), (transactions, items)
    return (
        OperatorWrite(BLOCK_ACCOUNT, bound.steps(BLOCK), ledger).tool(),
        OperatorWrite(UNBLOCK_ACCOUNT, bound.steps(UNBLOCK), ledger).tool(),
    )
