"""The administrator's Leo issues and switches promo codes (ADR 0098 LO-D6).

`admin.create_promo` adds a percent-off code for every plan; `admin.switch_promo` turns a code
off or on again. Both are the admin panel's operations on the plan catalogue: a code works for
stores the moment it is active, so each waits for the operator's approval on a card naming the
code and its terms. A code that breaks a rule of the catalogue is refused when it is planned.
"""

from dataclasses import replace
from datetime import date, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool
from gorbusha.core.agent_tools.operator import operator_wording
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.operator_writes import OperatorWrite, Planned
from gorbusha.features.billing.application.promo_codes import PromoCodes
from gorbusha.features.billing.domain.promos import PromoCode, PromoRuleError

TOOLSET: Final = "pricing"


class CreatePromo(BaseModel):
    model_config = {"extra": "forbid"}

    code: str = Field(min_length=3, max_length=40, description="The code stores type.")
    percent_off: int = Field(ge=1, le=100, description="The discount, percent.")
    max_redemptions: int | None = Field(default=None, ge=1, description="Uses in all; null: any.")
    valid_until: date | None = Field(default=None, description="The last day it works.")
    first_payment_only: bool = Field(default=False, description="Only a store's first payment.")


class SwitchPromo(BaseModel):
    model_config = {"extra": "forbid"}

    promo_id: UUID = Field(description="The code, as platform.promo_codes lists it.")
    active: bool = Field(description="false turns it off, true on again.")


class PromoDone(BaseModel):
    promo_id: UUID = Field(description="The code.")
    code: str = Field(description="Its text.")
    active: bool = Field(description="Whether it works now.")


CREATE_WORDING: Final = operator_wording("agent.admin.create_promo", {
    "en": "Create a promo code", "ru": "Создать промокод", "de": "Gutscheincode anlegen",
    "fr": "Créer un code promo", "es": "Crear un código promocional",
    "it": "Crea un codice promozionale", "pt-BR": "Criar um código promocional",
    "nl": "Kortingscode aanmaken", "tr": "Promosyon kodu oluştur", "ar": "إنشاء رمز ترويجي",
    "hi": "प्रोमो कोड बनाएँ", "id": "Buat kode promo", "ja": "プロモコードを作成",
    "ko": "프로모션 코드 만들기", "vi": "Tạo mã khuyến mãi", "zh-Hant": "建立優惠碼",
})  # fmt: skip
SWITCH_WORDING: Final = operator_wording("agent.admin.switch_promo", {
    "en": "Switch a promo code", "ru": "Включить или выключить промокод",
    "de": "Gutscheincode umschalten", "fr": "Activer ou désactiver un code promo",
    "es": "Activar o desactivar un código", "it": "Attiva o disattiva un codice",
    "pt-BR": "Ativar ou desativar um código", "nl": "Kortingscode aan- of uitzetten",
    "tr": "Promosyon kodunu aç veya kapat", "ar": "تفعيل رمز ترويجي أو إيقافه",
    "hi": "प्रोमो कोड चालू या बंद करें", "id": "Aktifkan atau nonaktifkan kode promo",
    "ja": "プロモコードの有効・無効を切替", "ko": "프로모션 코드 켜기/끄기",
    "vi": "Bật hoặc tắt mã khuyến mãi", "zh-Hant": "啟用或停用優惠碼",
})  # fmt: skip
CREATE_PROMO: Final = ToolSpec(
    name="admin.create_promo", toolset=TOOLSET,
    description=(
        "Create a percent-off promo code for every plan, optionally limited in uses, in time "
        "or to a store's first payment. Waits for the operator's approval."
    ),
    input=CreatePromo, output=PromoDone, effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE, result_budget=300,
    timeout=timedelta(seconds=20), previews=(CREATE_WORDING,), operator=True, mcp=False,
)  # fmt: skip
SWITCH_PROMO: Final = ToolSpec(
    name="admin.switch_promo", toolset=TOOLSET,
    description="Turn a promo code off, or on again. Waits for the operator's approval.",
    input=SwitchPromo, output=PromoDone, effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE, result_budget=300,
    timeout=timedelta(seconds=20), previews=(SWITCH_WORDING,), operator=True, mcp=False,
)  # fmt: skip
PROMO_TOOLS: Final = (CREATE_PROMO, SWITCH_PROMO)


def _terms(promo: PromoCode) -> str:
    parts = [f"-{promo.percent_off}%"]
    if promo.max_redemptions is not None:
        parts.append(f"≤ {promo.max_redemptions}")
    if promo.valid_until is not None:
        parts.append(f"≤ {promo.valid_until.isoformat()}")
    if promo.first_payment_only:
        parts.append("1st")
    return ", ".join(parts)


def _promo(arguments: CreatePromo) -> PromoCode:
    return PromoCode(
        code=arguments.code.strip().upper(), percent_off=arguments.percent_off,
        max_redemptions=arguments.max_redemptions, valid_until=arguments.valid_until,
        first_payment_only=arguments.first_payment_only,
    )  # fmt: skip


class _Promos:
    def __init__(self, codes: PromoCodes) -> None:
        self._codes = codes

    @staticmethod
    async def describe_create(arguments: CreatePromo) -> Planned | ToolError:
        try:
            promo = _promo(arguments)
        except PromoRuleError:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "code"})
        return Planned(
            (promo.code,),
            promo.code,
            _terms(promo),
            {"arguments": arguments.model_dump(mode="json")},
        )

    async def create(self, data: dict[str, JsonValue]) -> PromoDone:
        arguments = CreatePromo.model_validate(data["arguments"])
        made = await self._codes.create(_promo(arguments))
        return PromoDone(promo_id=made.id, code=made.promo.code, active=made.promo.active)

    async def describe_switch(self, arguments: SwitchPromo) -> Planned | ToolError:
        found = next((c for c in await self._codes.codes() if c.id == arguments.promo_id), None)
        if found is None:
            return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "promo_id"})
        return Planned(
            (str(found.id),), found.promo.code, "on" if arguments.active else "off",
            {"promo_id": str(found.id), "active": arguments.active},
        )  # fmt: skip

    async def switch(self, data: dict[str, JsonValue]) -> PromoDone:
        active = data["active"] is True
        changed = await self._codes.change(
            UUID(str(data["promo_id"])), lambda promo: replace(promo, active=active)
        )
        return PromoDone(promo_id=changed.id, code=changed.promo.code, active=changed.promo.active)


def promo_tools(
    codes: PromoCodes, ledger: tuple[Transactions, ActionItems]
) -> tuple[AgentTool, ...]:
    """The operator's promo codes on cards."""
    promos = _Promos(codes)
    return (
        OperatorWrite(CREATE_PROMO, (promos.describe_create, promos.create), ledger).tool(),
        OperatorWrite(SWITCH_PROMO, (promos.describe_switch, promos.switch), ledger).tool(),
    )
