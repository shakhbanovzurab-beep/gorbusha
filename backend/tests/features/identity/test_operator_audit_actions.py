"""Every action the admin's audit log names is one its table accepts (nfr-17, ADR 0098 LO-D6).

The enum and the table's check are kept by hand on two sides — the contract and the migration —
so one row of each action is written and read back: an action the check forgets would fail the
very delivery that records an admin's read of a conversation.
"""

import uuid
from datetime import UTC, datetime

from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts import OperatorActed, OperatorAction
from gorbusha.features.identity.infrastructure.operator_audit import record_action
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_audit_log_accepts_every_action(db: DatabaseAccess, run_slot: RunSlot) -> None:
    target, subject = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope()) as session:
        for action in OperatorAction:
            event = OperatorActed(target_user_id=target, action=action, subject_id=subject)
            await record_action(session, new_id(), datetime.now(UTC), event)

    rows = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT action FROM operator_audit_events WHERE target_user_id = %s",
        (target,),
    )
    assert sorted(row["action"] for row in rows) == sorted(
        action.value for action in OperatorAction
    )
