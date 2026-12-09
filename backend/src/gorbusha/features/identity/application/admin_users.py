"""Finding a person and reading their card, for support (identity plan §3.4, SM-12).

By exact email the directory names the one home to read. By name both homes are read in
parallel and merged, newest account first: each home pages by id after the cursor, the
merge keeps the first `limit + 1`, so a page is the same whichever home holds the rows.
The card adds the live sessions, the latest sign-ins, the AI spend of today, the week and
the month over both homes (F6; cost rows stay where they were written).
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Final, cast
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Row, Select, Table, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.spend.reports import ZERO, SpendReports, UserSpend
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.pagination.keyset import Keyset
from gorbusha.core.pagination.page import Page, PageRequest, page_of
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.domain.accounts import AccountState
from gorbusha.features.identity.domain.directory import email_hmac
from gorbusha.features.identity.domain.emails import InvalidEmailError, normalize_email
from gorbusha.features.identity.domain.registration import NOT_ACCOUNTS
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.records import User
from gorbusha.features.identity.infrastructure.session_records import LoginEvent, RefreshSession
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountBrief, AccountKind

CARD_ROWS: Final = 20
USERS: Final = cast("Table", User.__table__)
NEWEST_FIRST: Final = Keyset((USERS.c.id,), descending=True)
SUMMARY: Final = (
    USERS.c.id, USERS.c.email, USERS.c.full_name, USERS.c.display_name, USERS.c.state,
    USERS.c.created_at, USERS.c.last_login_at,
)  # fmt: skip


class UserPosition(BaseModel):
    """Where a page of the search ends."""

    id: UUID


CODEC: Final = CursorCodec("identity.admin_users", UserPosition)


@dataclass(frozen=True, slots=True)
class UserSummary:
    """A found account."""

    id: UUID
    home: Home
    email: str
    full_name: str
    display_name: str | None
    state: AccountState
    created_at: datetime
    last_login_at: datetime | None
    # The person's primary account, supplier first; None for a person without one.
    account: AccountBrief | None = None


@dataclass(frozen=True, slots=True)
class UserCard:
    """What support sees of one account."""

    summary: UserSummary
    user: User
    sessions: Sequence[RefreshSession]
    sign_ins: Sequence[LoginEvent]
    spend: UserSpend


class AdminUsers:
    """Search and cards over both homes."""

    def __init__(
        self,
        transactions: HomeTransactions,
        directory: tuple[Directory, bytes],
        reports: SpendReports,
        ports: PortDirectory,
    ) -> None:
        self._transactions = transactions
        self._directory, self._directory_key = directory
        self._reports = reports
        self._ports = ports

    async def by_email(self, address: str) -> Page[UserSummary]:
        """The one account of an address, from the home the directory names."""
        try:
            normalized = normalize_email(address)
        except InvalidEmailError:
            return Page(items=[], next_cursor=None)
        record = await self._directory.find_fresh(email_hmac(self._directory_key, normalized))
        if record is None or record.state in NOT_ACCOUNTS:
            return Page(items=[], next_cursor=None)
        query: Select[tuple[Any, ...]] = select(*SUMMARY).where(USERS.c.id == record.user_id)
        async with self._transactions.begin(
            TenancyScope(record.home, record.user_id), read_only=True
        ) as session:
            rows = (await session.execute(query)).all()
            account = await self._primary_in(session, record.user_id)
        return Page(items=[_summary(row, record.home, account) for row in rows], next_cursor=None)

    async def by_name(self, text: str, request: PageRequest) -> Page[UserSummary]:
        """Accounts whose full or display name contains the text, newest first."""
        pattern = f"%{_escaped(text)}%"
        after = None if request.cursor is None else (CODEC.decode(request.cursor).id,)
        found = await asyncio.gather(
            *(self._named_in(home, pattern, after, request.limit) for home in active_homes())
        )
        merged = sorted(
            (pair for pairs in found for pair in pairs), key=lambda pair: pair[0].id, reverse=True
        )
        page = page_of(
            merged[: request.limit + 1], request, CODEC,
            lambda pair: _summary(*pair), lambda pair: UserPosition(id=pair[0].id),
        )  # fmt: skip
        enriched = await asyncio.gather(*(self._enriched(item) for item in page.items))
        return Page(items=list(enriched), next_cursor=page.next_cursor)

    async def card(self, user_id: UUID) -> UserCard:
        """The account, its sessions, sign-ins and AI spend."""
        home = await self._directory.home_of(user_id)
        if home is None:
            raise AppError("user_not_found", HTTPStatus.NOT_FOUND)
        async with self._transactions.begin(TenancyScope(home, user_id), read_only=True) as session:
            user = await session.get(User, user_id)
            if user is None:
                raise AppError("user_not_found", HTTPStatus.NOT_FOUND)
            sessions = (
                await session.scalars(
                    select(RefreshSession)
                    .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
                    .order_by(RefreshSession.last_used_at.desc())
                    .limit(CARD_ROWS)
                )
            ).all()
            sign_ins = (
                await session.scalars(
                    select(LoginEvent)
                    .where(LoginEvent.user_id == user_id)
                    .order_by(LoginEvent.created_at.desc())
                    .limit(CARD_ROWS)
                )
            ).all()
            account = await self._primary_in(session, user_id)
        at = datetime.now(UTC)
        # Строки расходов остаются в доме, где записаны: после переноса их два.
        homes_spend = await asyncio.gather(
            *(self._reports.user_spend(each, user_id, at) for each in active_homes())
        )
        spend = UserSpend(
            sum((part.today_usd for part in homes_spend), ZERO),
            sum((part.week_usd for part in homes_spend), ZERO),
            sum((part.month_usd for part in homes_spend), ZERO),
        )
        summary = UserSummary(
            user.id, home, user.email, user.full_name, user.display_name,
            AccountState(user.state), user.created_at, user.last_login_at, account,
        )  # fmt: skip
        return UserCard(summary, user, sessions, sign_ins, spend)

    async def _primary_in(self, session: AsyncSession, user_id: UUID) -> AccountBrief | None:
        """The person's primary account read in an already scoped session."""
        found = await self._ports.get(ACCOUNT_READER).accounts_of(session, [user_id])
        return _primary(found.get(user_id, ()))

    async def _enriched(self, summary: UserSummary) -> UserSummary:
        """A list row with its primary account; the person's own scope admits the read."""
        async with self._transactions.begin(
            TenancyScope(summary.home, summary.id), read_only=True
        ) as session:
            return replace(summary, account=await self._primary_in(session, summary.id))

    async def _named_in(
        self, home: Home, pattern: str, after: tuple[UUID] | None, limit: int
    ) -> list[tuple[Row[Any], Home]]:
        named: Select[tuple[Any, ...]] = select(*SUMMARY).where(
            or_(USERS.c.full_name.ilike(pattern), USERS.c.display_name.ilike(pattern)),
            USERS.c.state != AccountState.DELETED.value,
        )
        statement = NEWEST_FIRST.page(named, after, limit)
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            rows = (await session.execute(statement)).all()
        return [(row, home) for row in rows]


def _escaped(text: str) -> str:
    """The text as a literal inside LIKE: its wildcards and the escape stand for themselves."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _summary(row: Row[Any], home: Home, account: AccountBrief | None = None) -> UserSummary:
    return UserSummary(
        row.id, home, row.email, row.full_name, row.display_name, AccountState(row.state),
        row.created_at, row.last_login_at, account,
    )  # fmt: skip


def _primary(briefs: Sequence[AccountBrief]) -> AccountBrief | None:
    """The supplier first, then the store, as the portal chooses the primary account."""
    if not briefs:
        return None
    order = (AccountKind.SUPPLIER, AccountKind.STORE)
    return min(briefs, key=lambda brief: order.index(brief.kind))
