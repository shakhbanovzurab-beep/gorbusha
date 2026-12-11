"""Accounts counted for the platform operator's Leo (agent AG-D5): accounts by state, and those
registered in the last days; counts only, read as the admin's search reads."""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.application.account_counts import AccountCountsReader
from gorbusha.features.identity.infrastructure.records import User
from tests.harness.database_access import DatabaseAccess


async def test_accounts_are_counted_by_state_and_by_registration(db: DatabaseAccess) -> None:
    reader = AccountCountsReader(db.transactions)
    before = await reader.counts(30)
    now = datetime.now(UTC)
    accounts = [
        ("active", now), ("frozen", now - timedelta(days=60)),
        ("active", now - timedelta(days=60)),
    ]  # fmt: skip
    for state, created in accounts:
        user_id = uuid.uuid4()
        async with db.transactions.begin(TenancyScope(user_id)) as session:
            session.add(
                User(id=user_id, email=f"{user_id.hex[:12]}@example.com", full_name="A",
                     language="en", state=state, created_at=created)
            )  # fmt: skip

    after = await reader.counts(30)

    def grew(state: str) -> int:
        return int(after.by_state.get(state, 0)) - int(before.by_state.get(state, 0))

    assert (grew("active"), grew("frozen")) == (2, 1)
    assert after.registered - before.registered == 1
