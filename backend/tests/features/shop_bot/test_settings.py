"""The storefront settings and their manager-username guard."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.shop_bot.application.settings import SettingsPatch, ShopSettingsService
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER
from tests.features.shop_bot.doubles import Sender
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_enabling_needs_a_manager_username(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    service = ShopSettingsService(db.transactions)
    account = uuid.uuid4()

    with pytest.raises(AppError) as refused:
        await service.write(account, SettingsPatch(enabled=True))

    assert refused.value.code == "shop_manager_username_required"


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
            manager_username="shop_manager",
            contact_phone="+7 999 000-00-00",
        ),
    )
    loaded = await service.read(account)
    foreign = await service.read(other)

    assert saved.enabled is True
    assert loaded.title == "ТехноМир"
    assert loaded.manager_username == "shop_manager"
    assert foreign.enabled is False
    assert foreign.title == ""


async def test_a_bad_manager_username_is_refused(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    service = ShopSettingsService(db.transactions)

    with pytest.raises(AppError) as refused:
        await service.write(
            uuid.uuid4(),
            SettingsPatch(enabled=True, manager_username="not a username"),
        )

    assert refused.value.code == "shop_manager_username_invalid"


async def test_manager_username_accepts_at_prefix_and_link(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    service = ShopSettingsService(db.transactions)
    account = uuid.uuid4()

    saved = await service.write(
        account,
        SettingsPatch(enabled=True, manager_username="https://t.me/shop_manager/?x=1"),
    )

    assert saved.manager_username == "shop_manager"


async def test_opening_and_closing_the_showcase_syncs_the_bot_menu(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sender = Sender()
    ports = PortDirectory()
    ports.install([BOT_SENDER.bind(sender)])
    service = ShopSettingsService(db.transactions, ports)
    account = uuid.uuid4()

    await service.write(account, SettingsPatch(enabled=True, manager_username="shop_manager"))
    await service.write(account, SettingsPatch(title="Новое название"))
    await service.write(account, SettingsPatch(enabled=False))

    assert sender.menu_syncs == [account, account]
