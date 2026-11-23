"""An open write's answer is replayed by its account and key (G5.3)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.features.api_access.application.idempotency import (
    IdempotentWrite,
    OpenIdempotency,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_repeat_returns_the_first_answer_and_another_path_is_refused(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    account, other = uuid.uuid4(), uuid.uuid4()
    service = OpenIdempotency(homes.transactions)
    write = IdempotentWrite(account, "key-1", "/v1/open/orders", 201, {"id": "ЗК-1"})

    await service.put(Home.RU, write)
    again = await service.get(Home.RU, account, "key-1", "/v1/open/orders")
    with pytest.raises(AppError) as reused:
        await service.get(Home.RU, account, "key-1", "/v1/open/sales")
    foreign = await service.get(Home.RU, other, "key-1", "/v1/open/orders")

    assert again is not None
    assert again.status == 201
    assert again.body == {"id": "ЗК-1"}
    assert reused.value.code == "idempotency_key_reused"
    assert foreign is None
