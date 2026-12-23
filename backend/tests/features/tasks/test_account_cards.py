"""The board of an account over its API: every member works with every card (G8.2)."""

import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import pytest_asyncio

from tests.features.tasks.board_helpers import cards_of, code_of, column_ids
from tests.features.tasks.task_bench import TaskBench

STORE = {"X-Portal-Role": "store"}


@dataclass
class Team:
    """A store with its owner and a colleague, and the owner's board in it."""

    bench: TaskBench
    org: uuid.UUID
    owner: uuid.UUID
    mate: uuid.UUID
    board_id: str = ""

    async def call(
        self, who: uuid.UUID, method: str, path: str, body: object = None
    ) -> httpx.Response:
        """A request from the store's panel."""
        return await self.bench.call(who, method, path, body, **STORE)

    async def board(self, who: uuid.UUID) -> dict[str, Any]:
        """The board as the person's screen reads it."""
        answer = await self.call(who, "GET", f"/v1/boards/{self.board_id}")
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    async def card(self, who: uuid.UUID, title: str, column_id: str) -> str:
        """A new card on top of a column."""
        body = {"title": title, "column_id": column_id, "position": 0}
        answer = await self.call(who, "POST", f"/v1/boards/{self.board_id}/cards", body)
        assert answer.status_code == 201, answer.text
        return str(answer.json()["id"])

    async def change(self, who: uuid.UUID, card: str, **body: object) -> httpx.Response:
        """A card's change on the board."""
        return await self.call(who, "PATCH", f"/v1/boards/{self.board_id}/cards/{card}", body)


@pytest_asyncio.fixture
async def team(task_bench: TaskBench) -> Team:
    """The store, its two people and a shared board."""
    found = Team(task_bench, uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    await task_bench.workspace(found.org, found.owner, found.mate)
    await task_bench.connection.execute(
        "UPDATE organizations SET kind = 'store' WHERE id = %s", (found.org,)
    )
    body = {"name": "Работа", "icon": "briefcase", "template": "simple"}
    made = await found.call(found.owner, "POST", "/v1/boards", body)
    assert made.status_code == 201, made.text
    found.board_id = str(made.json()["id"])
    return found


async def test_a_card_is_made_copied_moved_and_edited_by_either_member(team: Team) -> None:
    todo, doing, done = column_ids(await team.board(team.owner))
    first = await team.card(team.owner, "Первая", todo)
    second = await team.card(team.mate, "Вторая", todo)
    copy = await team.call(
        team.mate, "POST", f"/v1/boards/{team.board_id}/cards",
        {"title": "Копия", "column_id": done, "position": 0, "copy_of": first},
    )  # fmt: skip
    moved = await team.change(team.mate, first, column_id=doing, position=0)
    renamed = await team.change(team.owner, second, title="Новая", priority="high")
    seen_by_owner, seen_by_mate = await team.board(team.owner), await team.board(team.mate)

    assert (copy.status_code, moved.status_code, renamed.status_code) == (201, 200, 200)
    assert copy.json()["space"]["workspace_id"] == str(team.org)
    assert (renamed.json()["title"], renamed.json()["priority"]) == ("Новая", "high")
    for detail in (seen_by_owner, seen_by_mate):
        assert cards_of(detail, 0) == [second]
        assert cards_of(detail, 1) == [first]
        assert cards_of(detail, 2) == [copy.json()["id"]]


async def test_a_card_a_colleague_placed_stays_where_it_is(team: Team) -> None:
    _, doing, _ = column_ids(await team.board(team.owner))
    below = await team.card(team.owner, "Нижняя", doing)
    await team.card(team.owner, "Верхняя", doing)
    assigned = await team.call(
        team.owner, "PATCH", f"/v1/tasks/{below}", {"assignee_id": str(team.mate)}
    )
    before = cards_of(await team.board(team.owner), 1)
    for _ in range(2):
        assert cards_of(await team.board(team.mate), 1) == before
    panel = await team.call(team.mate, "GET", f"/v1/tasks/{below}")

    assert assigned.status_code == 200, assigned.text
    assert before[1] == below
    assert panel.json()["placement"]["board_id"] == team.board_id
    assert panel.json()["placement"]["column_id"] == doing


async def test_a_status_set_in_the_panel_moves_the_shared_card(team: Team) -> None:
    todo, _, _ = column_ids(await team.board(team.owner))
    card = await team.card(team.owner, "Отгрузить", todo)
    done = await team.call(team.mate, "PATCH", f"/v1/tasks/{card}", {"status": "done"})

    assert done.status_code == 200, done.text
    assert cards_of(await team.board(team.owner), 2) == [card]


async def test_a_card_carries_parts_values_and_clocks_from_a_colleague(team: Team) -> None:
    todo, _, _ = column_ids(await team.board(team.owner))
    card = await team.card(team.owner, "С полями", todo)
    sticker = await team.call(
        team.owner, "POST", f"/v1/boards/{team.board_id}/stickers",
        {"kind": "number", "name": "Сумма"},
    )  # fmt: skip
    assert sticker.status_code == 201, sticker.text
    path = f"/v1/tasks/{card}"
    answers = [
        await team.call(team.mate, "PUT", f"{path}/values/{sticker.json()['id']}", {"number": 5.0}),
        await team.call(team.mate, "POST", f"{path}/subtasks", {"title": "Пункт"}),
        await team.call(team.mate, "POST", f"{path}/comments", {"body": "Готово"}),
        await team.call(team.mate, "POST", f"{path}/stopwatch/start"),
        await team.call(team.owner, "POST", f"{path}/stopwatch/stop"),
        await team.call(team.owner, "PUT", f"{path}/timer", {"length_ms": 60_000}),
        await team.call(team.mate, "DELETE", f"{path}/timer"),
    ]

    assert [answer.status_code for answer in answers] == [200, 201, 201, 200, 200, 200, 200], [
        answer.text for answer in answers
    ]


async def test_a_personal_task_that_landed_on_the_shared_board_is_worked_with(team: Team) -> None:
    landed = str(await team.bench.task(team.owner))
    todo, doing, _ = column_ids(await team.board(team.owner))
    assert cards_of(await team.board(team.owner), 0) == [landed]
    answers = [
        await team.change(team.owner, landed, column_id=doing, position=0),
        await team.change(team.owner, landed, title="Моя"),
        await team.call(team.owner, "PATCH", f"/v1/tasks/{landed}", {"priority": "low"}),
        await team.call(team.owner, "POST", f"/v1/tasks/{landed}/subtasks", {"title": "Пункт"}),
        await team.call(team.owner, "DELETE", f"/v1/tasks/{landed}"),
    ]

    assert [answer.status_code for answer in answers] == [200, 200, 200, 201, 204], [
        answer.text for answer in answers
    ]
    assert cards_of(await team.board(team.owner), 1) == []
    assert todo != doing


async def test_deleting_the_board_takes_its_cards_and_an_outsider_sees_nothing(team: Team) -> None:
    todo, doing, _ = column_ids(await team.board(team.owner))
    one = await team.card(team.owner, "Одна", todo)
    two = await team.card(team.mate, "Другая", doing)
    stranger = await team.bench.call(uuid.uuid4(), "GET", f"/v1/boards/{team.board_id}")
    column = await team.call(team.mate, "DELETE", f"/v1/boards/{team.board_id}/columns/{doing}")
    deleted = await team.call(team.owner, "DELETE", f"/v1/tasks/{one}")
    board = await team.call(team.owner, "DELETE", f"/v1/boards/{team.board_id}")
    gone = await team.call(team.mate, "GET", f"/v1/tasks/{two}")

    assert (stranger.status_code, code_of(stranger)) == (404, "board_not_found")
    assert column.status_code in {204, 409}
    assert (deleted.status_code, board.status_code) == (204, 204)
    assert (gone.status_code, code_of(gone)) == (404, "task_not_found")
