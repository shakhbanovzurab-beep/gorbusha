"""Asking a model about the goods the tree leaves in doubt, and keeping its answers (ADR 0128)."""

import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence

from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import ScopedTaskPayload, TaskPayload
from gorbusha.features.inventory.application.supply_sorter import SupplySorter
from gorbusha.features.inventory.domain.products import ProductPatch
from gorbusha.features.inventory.infrastructure.category_model import (
    AskedGood,
    CategoryAnswerError,
    CategoryModelError,
    OfferedCategory,
)
from tests.features.inventory.test_products import category_service
from tests.features.shop_bot.supply_world import OnDemand, open_on_demand, whale
from tests.harness.database_access import DatabaseAccess

VACUUM = "Dyson V15 Detect"


class Chooser:
    """Answers with the category whose path is named for the good, and counts the questions."""

    def __init__(self, answers: Mapping[str, str | None]) -> None:
        self.answers = answers
        self.asked: list[list[str]] = []
        self.offered: Sequence[OfferedCategory] = ()
        self.failure: Exception | None = None
        self.meanwhile: Callable[[], Awaitable[object]] | None = None

    async def choose(
        self, categories: Sequence[OfferedCategory], goods: Sequence[AskedGood]
    ) -> Mapping[str, uuid.UUID | None]:
        self.asked.append([good.name for good in goods])
        self.offered = categories
        if self.failure is not None:
            raise self.failure
        if self.meanwhile is not None:
            await self.meanwhile()
        ids = {item.path: item.id for item in categories}
        return {
            good.model: None if path is None else ids[path]
            for good in goods
            if good.name in self.answers
            for path in (self.answers[good.name],)
        }


class Queue:
    """Remembers what was queued."""

    def __init__(self) -> None:
        self.sent: list[uuid.UUID | None] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        assert isinstance(payload, ScopedTaskPayload)
        self.sent.append(payload.org_id)
        return task.name


async def run(world: OnDemand, chooser: Chooser) -> None:
    sorter = SupplySorter(world.db.transactions, world.trade.ports, chooser, Queue())
    await sorter.run(ScopedTaskPayload(org_id=world.store))


async def test_the_model_settles_a_doubt_once(db: DatabaseAccess) -> None:
    await whale(db, name=VACUUM)
    world = await open_on_demand(db)
    categories = category_service(db)
    await categories.create(world.store, "Чистота и порядок")
    chooser = Chooser({VACUUM: "Чистота и порядок"})
    await run(world, chooser)
    assert (await world.only()).category == "Чистота и порядок"
    # Рынок и дерево те же — спрашивать не о чем.
    await run(world, chooser)
    assert chooser.asked == [[VACUUM]]
    # Другое дерево спрашивает заново, новый поставщик известной модели — нет.
    await categories.create(world.store, "Подарки")
    await run(world, chooser)
    await whale(db, name=VACUUM)
    await run(world, chooser)
    assert len(chooser.asked) == 2


async def test_an_answer_the_good_refutes_is_not_applied(db: DatabaseAccess) -> None:
    await whale(db, name=VACUUM)
    world = await open_on_demand(db)
    categories = category_service(db)
    await categories.create(world.store, "Смартфоны")
    await categories.create(world.store, "Чистота и порядок")
    await run(world, Chooser({VACUUM: "Смартфоны"}))
    assert (await world.only()).category == ""


async def test_an_answer_about_an_older_tree_is_dropped(db: DatabaseAccess) -> None:
    await whale(db, name=VACUUM)
    world = await open_on_demand(db)
    categories = category_service(db)
    await categories.create(world.store, "Чистота и порядок")
    chooser = Chooser({VACUUM: "Чистота и порядок"})
    chooser.meanwhile = lambda: categories.create(world.store, "Подарки")
    await run(world, chooser)
    assert (await world.only()).category == ""
    chooser.meanwhile = None
    await run(world, chooser)
    assert (await world.only()).category == "Чистота и порядок"


async def test_a_failed_call_is_repeated_and_an_unusable_answer_is_not(db: DatabaseAccess) -> None:
    await whale(db, name=VACUUM)
    world = await open_on_demand(db)
    await category_service(db).create(world.store, "Чистота и порядок")
    chooser = Chooser({})
    for failure, asked in (
        (CategoryModelError("no_model_configured"), 1),
        (CategoryAnswerError("invalid_answer"), 2),
        (None, 2),
    ):
        chooser.failure = failure
        await run(world, chooser)
        assert len(chooser.asked) == asked
    assert (await world.only()).category == ""


async def test_the_store_s_own_goods_are_shown_as_examples(db: DatabaseAccess) -> None:
    await whale(db, name=VACUUM)
    world = await open_on_demand(db)
    await category_service(db).create(world.store, "Чистота и порядок")
    await world.add_own(1)
    own = next(item for item in await world.goods() if item.id is not None)
    assert own.id is not None
    await world.trade.products.update(
        world.store, own.id, ProductPatch(frozenset({"category"}), category="Чистота и порядок")
    )
    chooser = Chooser({})
    await run(world, chooser)
    assert chooser.offered[0].examples == (own.name,)


async def test_only_stores_with_the_broadcast_are_swept(
    db: DatabaseAccess, workers: DatabaseAccess
) -> None:
    first, second = await open_on_demand(db), await open_on_demand(db)
    await second.switch(on=False)
    queue = Queue()
    await SupplySorter(workers.transactions, first.trade.ports, Chooser({}), queue).sweep()
    assert queue.sent == [first.store]
