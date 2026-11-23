"""Whiteboards belong to their person or their account (G8.13)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.features.whiteboards.application.boards import Access, SceneDraft, Whiteboards
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


async def test_a_personal_board_and_an_account_board_do_not_leak(
    homes: DatabaseAccess,
) -> None:
    store, user, _ = await seed(homes)
    boards = Whiteboards(homes.transactions)
    personal = Access(Home.RU, user)
    account = Access(Home.RU, user, store)

    mine = await boards.create(personal, "Мои мысли")
    shared = await boards.create(account, "Команда")
    other = Access(Home.RU, uuid.uuid4(), store)

    assert [item.id for item in await boards.list(account)] == [shared.id, mine.id]
    assert [item.id for item in await boards.list(other)] == [shared.id]
    assert [item.id for item in await boards.list(Access(Home.RU, uuid.uuid4()))] == []
    with pytest.raises(AppError, match="whiteboard_not_found"):
        await boards.read(Access(Home.RU, uuid.uuid4()), shared.id)


async def test_a_scene_saves_once_per_version_and_duplicates_with_its_content(
    homes: DatabaseAccess,
) -> None:
    store, user, _ = await seed(homes)
    boards = Whiteboards(homes.transactions)
    access = Access(Home.RU, user, store)
    board = await boards.create(access, "Схема")
    elements = [{"id": "a", "version": 1, "type": "rectangle"}]

    first = await boards.save(access, board.id, SceneDraft(elements, {}, 0))
    second = await boards.save(access, board.id, SceneDraft(elements, {}, first))
    with pytest.raises(AppError, match="scene_stale"):
        await boards.save(access, board.id, SceneDraft(elements, {}, first))

    scene = await boards.scene(access, board.id)
    copy = await boards.duplicate(access, board.id)
    copied = await boards.scene(access, copy.id)

    assert (first, second) == (1, 2)
    assert scene.version == 2
    assert '"a"' in copied.elements
