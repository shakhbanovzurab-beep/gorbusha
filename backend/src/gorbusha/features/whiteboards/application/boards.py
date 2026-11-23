"""Whiteboards: list, create, rename, duplicate, delete and save a scene (G8.13)."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.whiteboards.infrastructure.records import Scene, Whiteboard

MAX_ELEMENTS = 20_000
MAX_ELEMENT_BYTES = 4_194_304
MAX_FILE_BYTES = 8_388_608
EMPTY_SCENE = ("[]", "{}")


@dataclass(frozen=True, slots=True)
class Access:
    """Who works with the boards: their home, person and the panel's account."""

    home: Home
    user_id: UUID
    account_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class BoardFacts:
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SceneFacts:
    elements: str
    files: str
    version: int
    updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class SceneDraft:
    elements: list[dict[str, object]]
    files: dict[str, object]
    version: int


class Whiteboards:
    """The person's boards and the account's shared boards."""

    def __init__(
        self,
        transactions: HomeTransactions,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._clock = clock

    def _scope(self, access: Access) -> TenancyScope:
        return TenancyScope(access.home, access.user_id, access.account_id)

    def _visible(self, access: Access) -> tuple[ColumnElement[bool], ...]:
        personal = and_(Whiteboard.org_id.is_(None), Whiteboard.user_id == access.user_id)
        if access.account_id is None:
            return (personal,)
        return (or_(Whiteboard.org_id == access.account_id, personal),)

    async def list(self, access: Access) -> tuple[BoardFacts, ...]:
        async with self._transactions.begin(self._scope(access), read_only=True) as session:
            rows = list(
                await session.scalars(
                    select(Whiteboard)
                    .where(*self._visible(access))
                    .order_by(Whiteboard.updated_at.desc(), Whiteboard.id)
                )
            )
        return tuple(_board(row) for row in rows)

    async def create(self, access: Access, title: str) -> BoardFacts:
        now = self._clock()
        row = Whiteboard(
            id=new_id(),
            user_id=access.user_id,
            org_id=access.account_id,
            title=_title(title),
            created_at=now,
            updated_at=now,
        )
        async with self._transactions.begin(self._scope(access)) as session:
            session.add(row)
            await session.flush()
        return _board(row)

    async def read(self, access: Access, board_id: UUID) -> BoardFacts:
        async with self._transactions.begin(self._scope(access), read_only=True) as session:
            row = await self._get(session, access, board_id)
        return _board(row)

    async def rename(self, access: Access, board_id: UUID, title: str) -> BoardFacts:
        async with self._transactions.begin(self._scope(access)) as session:
            row = await self._get(session, access, board_id, lock=True)
            row.title, row.updated_at = _title(title), self._clock()
            await session.flush()
        return _board(row)

    async def delete(self, access: Access, board_id: UUID) -> None:
        async with self._transactions.begin(self._scope(access)) as session:
            await self._get(session, access, board_id, lock=True)
            await session.execute(delete(Whiteboard).where(Whiteboard.id == board_id))

    async def duplicate(self, access: Access, board_id: UUID) -> BoardFacts:
        now = self._clock()
        async with self._transactions.begin(self._scope(access)) as session:
            source = await self._get(session, access, board_id)
            copy = Whiteboard(
                id=new_id(),
                user_id=access.user_id,
                org_id=access.account_id,
                title=_title(f"{source.title} (копия)"),
                created_at=now,
                updated_at=now,
            )
            session.add(copy)
            scene = await session.get(Scene, board_id)
            if scene is not None:
                session.add(
                    Scene(
                        whiteboard_id=copy.id,
                        user_id=access.user_id,
                        org_id=access.account_id,
                        version=1,
                        elements=scene.elements,
                        files=scene.files,
                        updated_by=access.user_id,
                        updated_at=now,
                    )
                )
            await session.flush()
        return _board(copy)

    async def scene(self, access: Access, board_id: UUID) -> SceneFacts:
        async with self._transactions.begin(self._scope(access), read_only=True) as session:
            await self._get(session, access, board_id)
            row = await session.get(Scene, board_id)
        if row is None:
            return SceneFacts(*EMPTY_SCENE, 0, None)
        return SceneFacts(
            json.dumps(row.elements, ensure_ascii=False),
            json.dumps(row.files, ensure_ascii=False),
            row.version,
            row.updated_at,
        )

    async def save(self, access: Access, board_id: UUID, draft: SceneDraft) -> int:
        _check_size(draft)
        now = self._clock()
        async with self._transactions.begin(self._scope(access)) as session:
            board = await self._get(session, access, board_id, lock=True)
            row = await session.scalar(
                select(Scene).where(Scene.whiteboard_id == board_id).with_for_update()
            )
            if row is None:
                if draft.version != 0:
                    raise _stale(0)
                row = Scene(
                    whiteboard_id=board_id,
                    user_id=access.user_id,
                    org_id=access.account_id,
                    version=1,
                    elements=draft.elements,
                    files=draft.files,
                    updated_by=access.user_id,
                    updated_at=now,
                )
                session.add(row)
            else:
                if row.version != draft.version:
                    raise _stale(row.version)
                row.version += 1
                row.elements, row.files = draft.elements, draft.files
                row.updated_by, row.updated_at = access.user_id, now
            board.updated_at = now
            await session.flush()
        return row.version

    async def can_view(self, access: Access, board_id: UUID) -> bool:
        async with self._transactions.begin(self._scope(access), read_only=True) as session:
            return (
                await session.scalar(
                    select(Whiteboard.id).where(Whiteboard.id == board_id, *self._visible(access))
                )
            ) is not None

    async def _get(
        self, session: AsyncSession, access: Access, board_id: UUID, *, lock: bool = False
    ) -> Whiteboard:
        query = select(Whiteboard).where(Whiteboard.id == board_id, *self._visible(access))
        row = await session.scalar(query.with_for_update() if lock else query)
        if row is None:
            raise AppError("whiteboard_not_found", HTTPStatus.NOT_FOUND)
        return row


def _title(raw: str) -> str:
    title = " ".join(raw.split())
    if not 0 < len(title) <= 120:
        raise AppError("whiteboard_title_invalid", HTTPStatus.UNPROCESSABLE_CONTENT)
    return title


def _check_size(draft: SceneDraft) -> None:
    if len(draft.elements) > MAX_ELEMENTS:
        raise AppError("scene_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    elements = json.dumps(draft.elements, ensure_ascii=False, separators=(",", ":")).encode()
    files = json.dumps(draft.files, ensure_ascii=False, separators=(",", ":")).encode()
    if len(elements) > MAX_ELEMENT_BYTES or len(files) > MAX_FILE_BYTES:
        raise AppError("scene_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)


def _stale(version: int) -> AppError:
    return AppError("scene_stale", HTTPStatus.CONFLICT, params={"version": version})


def _board(row: Whiteboard) -> BoardFacts:
    return BoardFacts(row.id, row.title, row.created_at, row.updated_at)
