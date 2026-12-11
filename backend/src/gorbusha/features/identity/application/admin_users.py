"""Finding a person and reading their card, for support (identity plan §3.4, SM-12).

By exact email the directory names the account. By name the accounts are paged newest
first by id after the cursor. The card adds the live sessions, the latest sign-ins and the
AI spend of today, the week and the month (F6).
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

from gorbusha.core.ai.spend.reports import SpendReports, UserSpend
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.pagination.keyset import Keyset
from gorbusha.core.pagination.page import Page, PageRequest, page_of
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.domain.accounts import AccountState
from gorbusha.features.identity.domain.directory import NOT_ACCOUNTS, email_hmac
from gorbusha.features.identity.domain.emails import InvalidEmailError, normalize_email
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
    """Search and cards of accounts."""

    def __init__(
        self,
        transactions: Transactions,
        directory: tuple[Directory, bytes],
        reports: SpendReports,
        ports: PortDirectory,
    ) -> None:
        self._transactions = transactions
        self._directory, self._directory_key = directory
        self._reports = reports
        self._ports = ports

    async def by_email(self, address: str) -> Page[UserSummary]:
        """The one account of an address, as the directory names it."""
        try:
            normalized = normalize_email(address)
        except InvalidEmailError:
            return Page(items=[], next_cursor=None)
        record = await self._directory.find_fresh(email_hmac(self._directory_key, normalized))
        if record is None or record.state in NOT_ACCOUNTS:
            return Page(items=[], next_cursor=None)
        query: Select[tuple[Any, ...]] = select(*SUMMARY).where(USERS.c.id == record.user_id)
        async with self._transactions.begin(
            TenancyScope(record.user_id), read_only=True
        ) as session:
            rows = (await session.execute(query)).all()
            account = await self._primary_in(session, record.user_id)
        return Page(items=[_summary(row, account) for row in rows], next_cursor=None)

    async def by_name(self, text: str, request: PageRequest) -> Page[UserSummary]:
        """Accounts whose full or display name contains the text, newest first."""
        pattern = f"%{_escaped(text)}%"
        after = None if request.cursor is None else (CODEC.decode(request.cursor).id,)
        found = await self._named_in(pattern, after, request.limit)
        page = page_of(
            found, request, CODEC, _summary, lambda row: UserPosition(id=row.id),
        )  # fmt: skip
        enriched = await asyncio.gather(*(self._enriched(item) for item in page.items))
        return Page(items=list(enriched), next_cursor=page.next_cursor)

    async def card(self, user_id: UUID) -> UserCard:
        """The account, its sessions, sign-ins and AI spend."""
        async with self._transactions.begin(TenancyScope(user_id), read_only=True) as session:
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
        part = await self._reports.user_spend(user_id, at)
        spend = UserSpend(part.today_usd, part.week_usd, part.month_usd)
        summary = UserSummary(
            user.id, user.email, user.full_name, user.display_name,
            AccountState(user.state), user.created_at, user.last_login_at, account,
        )  # fmt: skip
        return UserCard(summary, user, sessions, sign_ins, spend)

    async def _primary_in(self, session: AsyncSession, user_id: UUID) -> AccountBrief | None:
        """The person's primary account read in an already scoped session."""
        found = await self._ports.get(ACCOUNT_READER).accounts_of(session, [user_id])
        return _primary(found.get(user_id, ()))

    async def _enriched(self, summary: UserSummary) -> UserSummary:
        """A list row with its primary account; the person's own scope admits the read."""
        async with self._transactions.begin(TenancyScope(summary.id), read_only=True) as session:
            return replace(summary, account=await self._primary_in(session, summary.id))

    async def _named_in(
        self, pattern: str, after: tuple[UUID] | None, limit: int
    ) -> list[Row[Any]]:
        named: Select[tuple[Any, ...]] = select(*SUMMARY).where(
            or_(USERS.c.full_name.ilike(pattern), USERS.c.display_name.ilike(pattern)),
            # Удаляемых администратор больше не видит: стирание уже идёт.
            USERS.c.state.not_in((AccountState.DELETING.value, AccountState.DELETED.value)),
        )
        statement = NEWEST_FIRST.page(named, after, limit)
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            rows = (await session.execute(statement)).all()
        return list(rows)


def _escaped(text: str) -> str:
    """The text as a literal inside LIKE: its wildcards and the escape stand for themselves."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _summary(row: Row[Any], account: AccountBrief | None = None) -> UserSummary:
    return UserSummary(
        row.id, row.email, row.full_name, row.display_name, AccountState(row.state),
        row.created_at, row.last_login_at, account,
    )  # fmt: skip


def _primary(briefs: Sequence[AccountBrief]) -> AccountBrief | None:
    """The supplier first, then the store, as the portal chooses the primary account."""
    if not briefs:
        return None
    order = (AccountKind.SUPPLIER, AccountKind.STORE)
    return min(briefs, key=lambda brief: order.index(brief.kind))
