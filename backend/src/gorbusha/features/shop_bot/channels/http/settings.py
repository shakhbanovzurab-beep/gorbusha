"""The showcase settings of the signed-in account (`/v1/shop-bot`)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.shop_bot.application.settings import (
    SettingsFacts,
    SettingsPatch,
    ShopSettingsService,
)
from gorbusha.features.shop_bot.channels.http.access import ShopAccess, require_shop
from gorbusha.features.workspaces.contracts import Permission


class SettingsOut(BaseModel):
    enabled: bool
    title: str
    description: str
    manager_chat_id: str | None
    contact_phone: str
    payment_terms: str
    delivery_terms: str


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    title: str | None = None
    description: str | None = None
    manager_chat_id: str | None = None
    contact_phone: str | None = None
    payment_terms: str | None = None
    delivery_terms: str | None = None


def settings_out(facts: SettingsFacts) -> SettingsOut:
    return SettingsOut(
        enabled=facts.enabled,
        title=facts.title,
        description=facts.description,
        manager_chat_id=facts.manager_chat_id,
        contact_phone=facts.contact_phone,
        payment_terms=facts.payment_terms,
        delivery_terms=facts.delivery_terms,
    )


def build_settings_router(
    settings: ShopSettingsService, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    router = APIRouter(prefix="/v1/shop-bot", tags=["shop-bot"])
    dependency = require_shop(transactions, ports, Permission.TEAM)

    @router.get("")
    async def read_settings(
        access: Annotated[ShopAccess, Depends(dependency)],
    ) -> SettingsOut:
        """The account's showcase settings; defaults before the first save."""
        return settings_out(await settings.read(access.home, access.account_id))

    @router.patch("")
    async def write_settings(
        access: Annotated[ShopAccess, Depends(dependency)], body: SettingsIn
    ) -> SettingsOut:
        """Change only the fields sent; enabling needs a manager chat."""
        facts = await settings.write(
            access.home,
            access.account_id,
            SettingsPatch(
                enabled=body.enabled,
                title=body.title,
                description=body.description,
                manager_chat_id=body.manager_chat_id,
                contact_phone=body.contact_phone,
                payment_terms=body.payment_terms,
                delivery_terms=body.delivery_terms,
                clear_manager=(
                    "manager_chat_id" in body.model_fields_set and body.manager_chat_id is None
                ),
            ),
        )
        return settings_out(facts)

    return router
