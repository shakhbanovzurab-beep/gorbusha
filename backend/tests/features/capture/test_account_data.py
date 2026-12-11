"""Capture's part of a person's export, transfer and erasure: the voice conversations' minutes."""

import uuid
from datetime import UTC, datetime

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.capture.application.account_data import CaptureAccountData
from gorbusha.features.capture.infrastructure.voice_records import VoiceSessionRecord
from tests.harness.database_access import DatabaseAccess


async def test_export_and_erasure_cover_the_conversations(db: DatabaseAccess) -> None:
    person, other = uuid.uuid4(), uuid.uuid4()
    started = datetime.now(UTC)
    for user_id in (person, other):
        async with db.transactions.begin(TenancyScope(user_id)) as session:
            session.add(
                VoiceSessionRecord(id=uuid.uuid4(), started_at=started, user_id=user_id, seconds=95)
            )
    handler = CaptureAccountData(db.transactions)
    russian = AccountRef(person)

    exported = {
        item.name: b"".join([chunk async for chunk in item.chunks])
        async for item in handler.export(russian)
    }
    await handler.erase(russian)

    assert set(exported) == {"capture_voice_sessions.jsonl"}
    assert b'"seconds": 95' in exported["capture_voice_sessions.jsonl"]
    assert str(other).encode() not in exported["capture_voice_sessions.jsonl"]
    assert await handler.remains(russian) == ()
    assert await handler.remains(AccountRef(other)) == ("capture_voice_sessions",)
