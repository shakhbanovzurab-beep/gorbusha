"""Replaying an open write by its account and Idempotency-Key (G5.3)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Any
from uuid import UUID

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.api_access.infrastructure.records import ApiIdempotencyRecord


@dataclass(frozen=True, slots=True)
class RecordedAnswer:
    status: int
    body: dict[str, Any]


@dataclass(frozen=True, slots=True)
class IdempotentWrite:
    """What one open write stored under its key."""

    account_id: UUID
    key: str
    path: str
    status: int
    body: dict[str, Any]
    request_hash: str | None = None


class OpenIdempotency:
    """The first answer of an open write; the same key returns it again."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def get(
        self,
        home: Home,
        account_id: UUID,
        key: str,
        path: str,
        request_hash: str | None = None,
    ) -> RecordedAnswer | None:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            record = await session.get(ApiIdempotencyRecord, (account_id, key))
        if record is None:
            return None
        if record.path != path:
            raise AppError("idempotency_key_reused", HTTPStatus.UNPROCESSABLE_ENTITY)
        if (
            request_hash is not None
            and record.request_hash is not None
            and record.request_hash != request_hash
        ):
            raise AppError("idempotency_key_reused", HTTPStatus.UNPROCESSABLE_ENTITY)
        return RecordedAnswer(record.status, dict(record.body))

    async def put(self, home: Home, write: IdempotentWrite) -> None:
        async with self._transactions.begin(TenancyScope(home, org_id=write.account_id)) as session:
            existing = await session.get(ApiIdempotencyRecord, (write.account_id, write.key))
            if existing is None:
                session.add(
                    ApiIdempotencyRecord(
                        account_id=write.account_id,
                        key=write.key,
                        path=write.path,
                        request_hash=write.request_hash,
                        status=write.status,
                        body=write.body,
                    )
                )
