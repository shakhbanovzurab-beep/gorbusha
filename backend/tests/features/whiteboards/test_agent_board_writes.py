"""Leo's writes on an account's board from a personal thread reach the stored scene (G8.13)."""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest_asyncio
from prometheus_client import CollectorRegistry

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.agent_tools.results import PlannedEffect
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.whiteboards.application.boards import Access, SceneDraft, Whiteboards
from gorbusha.features.whiteboards.channels.agent_board_specs import (
    DeleteBoard,
    DeleteElement,
    DrawArgs,
    DrawNode,
    EditElement,
    RenameBoard,
)
from gorbusha.features.whiteboards.channels.agent_board_writes import BoardWrites
from gorbusha.features.whiteboards.channels.agent_draw import DiagramWrites
from gorbusha.features.whiteboards.channels.agent_effects import BoardEffects
from gorbusha.features.whiteboards.channels.agent_element_writes import ElementWrites
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

ELEMENTS: list[dict[str, object]] = [
    {"id": "box", "type": "rectangle", "version": 1},
    {"id": "box-text", "type": "text", "text": "Было", "containerId": "box"},
    {"id": "arrow", "type": "arrow", "startBinding": {"elementId": "box"}},
    {"id": "other", "type": "text", "text": "Рядом"},
]


@dataclass(frozen=True, slots=True)
class BoardBench:
    """An account's board with a drawing, and a person of the account in a personal thread."""

    boards: Whiteboards
    effects: BoardEffects
    account: Access
    board_id: uuid.UUID
    context: ToolContext

    async def texts(self) -> dict[str, str | None]:
        """The words of each element stored on the board, by its id."""
        scene = await self.boards.scene(self.account, self.board_id)
        return {item["id"]: item.get("text") for item in json.loads(scene.elements)}


def planned(effect: object) -> PlannedEffect:
    """The plan of a write that nothing refused."""
    assert isinstance(effect, PlannedEffect), effect
    return effect


@pytest_asyncio.fixture
async def board(db: DatabaseAccess) -> BoardBench:
    """A board of the store with four elements."""
    store, user, _ = await seed(db)
    boards, account = Whiteboards(db.transactions), Access(user, store)
    created = await boards.create(account, "Схема")
    await boards.save(account, created.id, SceneDraft(ELEMENTS, {}, 0))
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    items = ActionItems(
        EffectLedger(EffectKeyMetrics(CollectorRegistry())),
        EventOutbox(EventTypes([ActionItemExecuted])),
    )
    # Диалог личный: аккаунт доски инструмент находит сам.
    context = ToolContext(
        TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(minutes=1)
    )
    effects = BoardEffects(db.transactions, boards, items, ports)
    return BoardBench(boards, effects, account, created.id, context)


async def test_new_words_of_an_element_are_stored(board: BoardBench) -> None:
    writes = ElementWrites(board.effects)
    arguments = EditElement(board_id=board.board_id, element_id="box-text", text="Стало")
    effect = planned(await writes.plan_edit(arguments, board.context))

    first = await writes.edit(effect, board.context, "edit-1")
    again = await writes.edit(effect, board.context, "edit-1")

    assert first.error is None
    assert again.output == first.output
    assert await board.texts() == {
        "box": None,
        "box-text": "Стало",
        "arrow": None,
        "other": "Рядом",
    }
    # Повтор того же действия версию не двигает.
    assert (await board.boards.scene(board.account, board.board_id)).version == 2


async def test_a_deleted_element_takes_its_text_and_arrows(board: BoardBench) -> None:
    writes = ElementWrites(board.effects)
    arguments = DeleteElement(board_id=board.board_id, element_id="box")
    effect = planned(await writes.plan_delete(arguments, board.context))

    result = await writes.delete(effect, board.context, "delete-1")

    assert result.error is None
    assert await board.texts() == {"other": "Рядом"}


async def test_a_diagram_is_appended_to_the_board(board: BoardBench) -> None:
    writes = DiagramWrites(board.effects)
    arguments = DrawArgs(board_id=board.board_id, nodes=[DrawNode(id="api", label="API")])
    effect = planned(await writes.plan(arguments, board.context))

    result = await writes.execute(effect, board.context, "draw-1")

    assert result.output is not None
    assert (result.output.elements, result.output.version) == (2, 2)
    assert list(await board.texts()) == [
        *(str(item["id"]) for item in ELEMENTS),
        "leo-api",
        "leo-api-text",
    ]


async def test_an_account_board_is_renamed_and_deleted_from_a_personal_thread(
    board: BoardBench,
) -> None:
    writes = BoardWrites(board.effects)
    renaming = RenameBoard(board_id=board.board_id, title="  Новая   схема ")
    rename = planned(await writes.plan_rename(renaming, board.context))
    delete = planned(await writes.plan_delete(DeleteBoard(board_id=board.board_id), board.context))

    renamed = await writes.rename(rename, board.context, "rename-1")
    title = (await board.boards.read(board.account, board.board_id)).title
    deleted = await writes.delete(delete, board.context, "delete-2")

    assert renamed.error is None
    assert title == "Новая схема"
    assert deleted.error is None
    assert await board.boards.list(board.account) == ()
