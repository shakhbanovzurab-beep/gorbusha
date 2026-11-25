"""Account boards are shared by the account's members (G8.2)."""

import uuid
from datetime import UTC, datetime

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.tasks.application.board_reads import BoardReads
from gorbusha.features.tasks.application.boards import BoardWrites
from gorbusha.features.tasks.domain.boards import BoardIcon, BoardTemplate
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.contracts import ACCESS_POLICY
from gorbusha.features.workspaces.infrastructure.organization_records import Membership
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


def ports() -> PortDirectory:
    directory = PortDirectory()
    directory.install([ACCESS_POLICY.bind(AccountAccessPolicy())])
    return directory


async def test_account_members_share_a_board_and_an_outsider_does_not(
    homes: DatabaseAccess,
) -> None:
    store, user, _ = await seed(homes)
    member = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        session.add(
            Membership(
                id=uuid.uuid4(), org_id=store, user_id=member, role="member", job_title="sales"
            )
        )
    directions = ports()
    writes = BoardWrites(
        homes.transactions,
        directions,
        EventOutbox(EventTypes(())),
        clock=lambda: datetime.now(UTC),
    )
    reads = BoardReads(homes.transactions, directions)
    owner = Principal(user_id=user, home=Home.RU, token_version=0, account_id=store)
    teammate = Principal(user_id=member, home=Home.RU, token_version=0, account_id=store)
    board = await writes.create(owner, ("Команда", BoardIcon.BRIEFCASE, BoardTemplate.SIMPLE), "ru")
    assert [item.id for item in (await reads.boards(teammate)).items] == [board.id]
    outsider = Principal(user_id=uuid.uuid4(), home=Home.RU, token_version=0)
    assert (await reads.boards(outsider)).items == ()
