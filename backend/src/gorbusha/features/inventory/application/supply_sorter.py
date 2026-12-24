"""Asking a model about the goods whose place the names alone do not settle (ADR 0128).

One run serves one store. It asks only about models the tree left in doubt and nobody has
answered for this tree; the answers are kept per model, so a new colour, a new price or another
supplier of a known model costs nothing. Without an answer the good simply stays where the tree
puts it, or without a category: the showcase never waits for the model.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched
from typing import Final, Protocol
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.features.catalog.contracts.supply import MARKET_SUPPLY, SupplyGoods
from gorbusha.features.inventory.application.category_tree import CategoryNode
from gorbusha.features.inventory.application.supply_filing import (
    basis_of,
    read_filing,
    read_tree,
)
from gorbusha.features.inventory.application.tasks import SORT_SUPPLY, InventoryTaskSender
from gorbusha.features.inventory.domain.filing import Filing
from gorbusha.features.inventory.infrastructure.category_model import (
    AskedGood,
    CategoryAnswerError,
    CategoryModelError,
    OfferedCategory,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.inventory.infrastructure.supply_records import (
    StoreSupplySettings,
    StoreSupplyVerdict,
)

BATCH: Final = 40
# Предел одного прохода: остальное дочитает следующий такт.
MAX_MODELS: Final = 400
EXAMPLES: Final = 3
log = structlog.stdlib.get_logger(__name__)


class CategoryChooser(Protocol):
    """Chooses among the offered categories: the model, or a test double."""

    async def choose(
        self, categories: Sequence[OfferedCategory], goods: Sequence[AskedGood]
    ) -> Mapping[str, UUID | None]:
        """The category of each answered good, None where nothing fits."""
        ...


@dataclass(frozen=True, slots=True)
class _Work:
    """What one run has to ask, read in one transaction."""

    filing: Filing
    categories: tuple[OfferedCategory, ...]
    asked: tuple[AskedGood, ...]
    tree_basis: str
    basis: str
    more: bool


class SupplySorter:
    """Settles the doubtful goods of one store, and finds the stores that have them."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        chooser: CategoryChooser,
        tasks: InventoryTaskSender,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._chooser = chooser
        self._tasks = tasks

    async def sweep(self) -> None:
        """Send one task per store with the broadcast on; a settled store ends it at once."""
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            stores = list(
                await session.scalars(
                    select(StoreSupplySettings.org_id)
                    .where(StoreSupplySettings.enabled)
                    .order_by(StoreSupplySettings.org_id)
                )
            )
        for org_id in stores:
            try:
                await self._tasks.send(SORT_SUPPLY, ScopedTaskPayload(org_id=org_id))
            except TaskQueueUnavailableError:
                log.warning("Очередь не приняла раскладку товаров: её отправит следующий обход")
                return

    async def run(self, payload: ScopedTaskPayload) -> None:
        """Ask about the store's doubtful models and keep the answers."""
        org_id = payload.org_id
        if org_id is None:
            return
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            work = await self._work(session, org_id)
        if work is None:
            return
        for batch in batched(work.asked, BATCH, strict=False):
            try:
                answers = await self._chooser.choose(work.categories, batch)
            except (AiCallError, CategoryModelError) as error:
                log.warning(
                    "Модель не разобрала товары по категориям",
                    org_id=str(org_id),
                    reason=str(error),
                )
                if isinstance(error, CategoryAnswerError):
                    # За негодный ответ уже заплачено: о той же пачке не спрашиваем каждый такт.
                    continue
                return
            await self._keep(org_id, work, batch, answers)
        await self._finish(org_id, work)

    async def _work(self, session: AsyncSession, org_id: UUID) -> _Work | None:
        settings = await session.get(StoreSupplySettings, org_id)
        if settings is None or not settings.enabled:
            return None
        market = await self._ports.get(MARKET_SUPPLY).goods(session)
        tree = await read_tree(session, org_id)
        basis = basis_of(tree, market.models)
        if settings.sorted_basis == basis:
            return None
        tree_basis = basis_of(tree)
        answered = set(
            await session.scalars(
                select(StoreSupplyVerdict.model).where(
                    StoreSupplyVerdict.org_id == org_id, StoreSupplyVerdict.basis == tree_basis
                )
            )
        )
        filing = await read_filing(session, org_id, market)
        asked = _doubtful(filing, market, answered) if tree else ()
        return _Work(
            filing=filing,
            categories=_offered(tree, await _examples(session, org_id)),
            asked=asked[:MAX_MODELS],
            tree_basis=tree_basis,
            basis=basis,
            more=len(asked) > MAX_MODELS,
        )

    async def _keep(
        self,
        org_id: UUID,
        work: _Work,
        batch: Sequence[AskedGood],
        answers: Mapping[str, UUID | None],
    ) -> None:
        """Store the answers; a choice the good's own facts refute counts as no category."""
        traits = {item.model: item for item in work.filing.goods.values()}
        now = datetime.now(UTC)
        rows = []
        for good in batch:
            if good.model not in answers:
                continue
            chosen = answers[good.model]
            if chosen is not None and work.filing.shelves.refutes(traits[good.model], chosen):
                chosen = None
            rows.append(
                {
                    "org_id": org_id,
                    "model": good.model,
                    "category_id": chosen,
                    "basis": work.tree_basis,
                    "decided_at": now,
                }
            )
        if not rows:
            return
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            # Пока модель думала, дерево могли изменить: ответ про старое дерево не нужен.
            if basis_of(await read_tree(session, org_id)) != work.tree_basis:
                return
            statement = insert(StoreSupplyVerdict).values(rows)
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=["org_id", "model"],
                    set_={
                        name: statement.excluded[name]
                        for name in ("category_id", "basis", "decided_at")
                    },
                )
            )

    async def _finish(self, org_id: UUID, work: _Work) -> None:
        """Remember that this tree and this market are settled and forget the old answers."""
        if work.more:
            return
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            settings = await session.get(StoreSupplySettings, org_id, with_for_update=True)
            if settings is None or basis_of(await read_tree(session, org_id)) != work.tree_basis:
                return
            settings.sorted_basis = work.basis
            await session.execute(
                delete(StoreSupplyVerdict).where(
                    StoreSupplyVerdict.org_id == org_id,
                    StoreSupplyVerdict.basis != work.tree_basis,
                )
            )
        if work.asked:
            log.info("Сомнительные товары разобраны", org_id=str(org_id), models=len(work.asked))


def _doubtful(filing: Filing, market: SupplyGoods, answered: set[str]) -> tuple[AskedGood, ...]:
    """One question per model in doubt, in a stable order."""
    found: dict[str, AskedGood] = {}
    for key, good in market.traits.items():
        if good.model in answered or good.model in found or not filing.doubtful(key):
            continue
        listings = market.by_key[key]
        groups = dict.fromkeys(" > ".join(item.groups) for item in listings if item.groups)
        found[good.model] = AskedGood(good.model, listings[0].name, good.brand, tuple(groups)[:3])
    return tuple(found[model] for model in sorted(found))


def _offered(
    tree: tuple[CategoryNode, ...], examples: Mapping[str, tuple[str, ...]]
) -> tuple[OfferedCategory, ...]:
    by_id = {item.id: item for item in tree}

    def path(node: CategoryNode) -> str:
        names, seen = [node.name], {node.id}
        while (parent := by_id.get(node.parent_id) if node.parent_id else None) is not None:
            if parent.id in seen:
                break
            seen.add(parent.id)
            names.append(parent.name)
            node = parent
        return " > ".join(reversed(names))

    return tuple(
        sorted(
            (
                OfferedCategory(item.id, path(item), examples.get(item.name.strip().casefold(), ()))
                for item in tree
            ),
            key=lambda item: item.path.casefold(),
        )
    )


async def _examples(session: AsyncSession, org_id: UUID) -> dict[str, tuple[str, ...]]:
    """A few of the store's own goods in each category: they show what it means by the name."""
    category = func.lower(func.trim(StoreProduct.category))
    place = func.row_number().over(partition_by=category, order_by=StoreProduct.updated_at.desc())
    ranked = (
        select(category.label("category"), StoreProduct.name, place.label("place"))
        .where(StoreProduct.org_id == org_id, category != "", StoreProduct.name != "")
        .subquery()
    )
    rows = await session.execute(
        select(ranked.c.category, ranked.c.name).where(ranked.c.place <= EXAMPLES)
    )
    found: dict[str, list[str]] = {}
    for key, name in rows:
        found.setdefault(key, []).append(name)
    return {key: tuple(names) for key, names in found.items()}
