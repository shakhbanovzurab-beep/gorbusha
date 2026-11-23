"""The support tables and their account isolation (G7.1)."""

import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.support.infrastructure.records import Ticket
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_support_tables_exist_in_both_homes(run_slot: RunSlot) -> None:
    for home in Home:
        for table in ("support_tickets", "support_messages", "support_attachments"):
            assert await fetch_value(
                run_slot.claimed.connections[home],
                "SELECT to_regclass(%s) IS NOT NULL",
                (f"public.{table}",),
            )
    assert await fetch_value(
        run_slot.claimed.connections[Home.EU],
        "SELECT to_regclass('public.support_canned_replies') IS NOT NULL",
    )


async def test_a_foreign_account_cannot_read_or_write_a_ticket(
    homes: DatabaseAccess,
) -> None:
    mine, theirs, user = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    ticket_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
        session.add(
            Ticket(
                id=ticket_id,
                account_id=mine,
                account_name="Магазин",
                account_email="store@example.ru",
                opened_by=user,
                number=1,
                subject="Не приходит заказ",
                category="bug",
            )
        )
    async with homes.transactions.begin(
        TenancyScope(Home.RU, uuid.uuid4(), theirs), read_only=True
    ) as session:
        assert list(await session.scalars(sa.select(Ticket))) == []
    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
            session.add(
                Ticket(
                    id=uuid.uuid4(),
                    account_id=theirs,
                    account_name="Другой",
                    account_email="other@example.ru",
                    opened_by=user,
                    number=2,
                    subject="Чужой",
                    category="other",
                )
            )


async def test_the_operator_flag_reads_every_accounts_ticket(
    homes: DatabaseAccess,
) -> None:
    mine, user = uuid.uuid4(), uuid.uuid4()
    ticket_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
        session.add(
            Ticket(
                id=ticket_id,
                account_id=mine,
                account_name="Магазин",
                account_email="store@example.ru",
                opened_by=user,
                number=3,
                subject="Нужна помощь",
                category="other",
            )
        )
    async with homes.transactions.begin(
        TenancyScope(Home.RU), read_only=True, operator=True
    ) as session:
        assert await session.scalar(sa.select(Ticket.id).where(Ticket.id == ticket_id)) == ticket_id
