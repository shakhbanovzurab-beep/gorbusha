"""The storefront settings and their manager-chat guard."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.shop_bot.application.settings import SettingsPatch, ShopSettingsService
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_enabling_needs_a_manager_chat(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    service = ShopSettingsService(db.transactions)
    account = uuid.uuid4()

    with pytest.raises(AppError) as refused:
        await service.write(account, SettingsPatch(enabled=True))

    assert refused.value.code == "shop_manager_chat_required"


async def test_settings_are_written_and_stay_per_account(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    service = ShopSettingsService(db.transactions)
    account, other = uuid.uuid4(), uuid.uuid4()

    saved = await service.write(
        account,
        SettingsPatch(
            enabled=True,
            title="ТехноМир",
            description="Телефоны и аксессуары",
            manager_chat_id="-100123",
            contact_phone="+7 999 000-00-00",
        ),
    )
    loaded = await service.read(account)
    foreign = await service.read(other)

    assert saved.enabled is True
    assert loaded.title == "ТехноМир"
    assert loaded.manager_chat_id == "-100123"
    assert foreign.enabled is False
    assert foreign.title == ""


async def test_a_bad_manager_chat_is_refused(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    service = ShopSettingsService(db.transactions)

    with pytest.raises(AppError) as refused:
        await service.write(
            uuid.uuid4(),
            SettingsPatch(enabled=True, manager_chat_id="not-a-chat"),
        )

    assert refused.value.code == "shop_manager_chat_invalid"
