"""The API request log and the settings overview (G5.4)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import ApiKeyStatus, status_of
from gorbusha.features.api_access.infrastructure.records import (
    ApiKeyRecord,
    ApiRequestLogRecord,
    TelegramConnectionRecord,
    WebhookEndpointRecord,
)

MAX_LOGS = 100
HOURS = 24


@dataclass(frozen=True, slots=True)
class LogEntry:
    """One accepted call as the route logger hands it over."""

    account_id: UUID
    key_id: UUID | None
    key_name: str
    method: str
    path: str
    status: int
    duration_ms: int
    error_code: str | None
    request_id: str | None
    ip: str | None


@dataclass(frozen=True, slots=True)
class LogFacts:
    id: UUID
    at: datetime
    method: str
    path: str
    status: int
    duration_ms: int
    key_id: UUID | None
    key_name: str
    ip: str | None
    error_code: str | None
    request_id: str | None


@dataclass(frozen=True, slots=True)
class LogPage:
    items: tuple[LogFacts, ...]
    requests: int
    errors: int


@dataclass(frozen=True, slots=True)
class OverviewFacts:
    active_keys: int
    requests_24h: int
    errors_24h: int
    webhook_endpoints: int
    telegram_connected: bool
    last_request_at: datetime | None
    hourly: tuple[int, ...]


class ApiLogs:
    """Writes one row per accepted external call and reads the account's journal."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def record(self, entry: LogEntry) -> None:
        async with self._transactions.begin(TenancyScope(org_id=entry.account_id)) as session:
            session.add(
                ApiRequestLogRecord(
                    id=new_id(),
                    account_id=entry.account_id,
                    key_id=entry.key_id,
                    key_name=entry.key_name,
                    method=entry.method[:16],
                    path=entry.path[:512],
                    status=entry.status,
                    duration_ms=max(0, entry.duration_ms),
                    error_code=entry.error_code,
                    request_id=entry.request_id,
                    ip=entry.ip,
                )
            )

    async def page(
        self,
        access: ApiAccess,
        *,
        key_id: UUID | None = None,
        status: str | None = None,
        query: str | None = None,
    ) -> LogPage:
        conditions: list[Any] = [ApiRequestLogRecord.account_id == access.account_id]
        if key_id is not None:
            conditions.append(ApiRequestLogRecord.key_id == key_id)
        if status == "success":
            conditions.append(ApiRequestLogRecord.status < 400)
        elif status == "error":
            conditions.append(ApiRequestLogRecord.status >= 400)
        term = (query or "").strip()
        if term:
            escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            conditions.append(
                (ApiRequestLogRecord.path.ilike(pattern, escape="\\"))
                | (ApiRequestLogRecord.method.ilike(pattern, escape="\\"))
                | (ApiRequestLogRecord.key_name.ilike(pattern, escape="\\"))
            )
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id),
            read_only=True,
        ) as session:
            rows = list(
                await session.scalars(
                    select(ApiRequestLogRecord)
                    .where(*conditions)
                    .order_by(ApiRequestLogRecord.at.desc())
                    .limit(MAX_LOGS)
                )
            )
            totals = (
                await session.execute(
                    select(
                        func.count(),
                        func.count().filter(ApiRequestLogRecord.status >= 400),
                    ).where(ApiRequestLogRecord.account_id == access.account_id)
                )
            ).one()
        return LogPage(
            tuple(_log(row) for row in rows),
            int(totals[0]),
            int(totals[1]),
        )

    async def overview(self, access: ApiAccess) -> OverviewFacts:
        now = datetime.now(UTC)
        border = now - timedelta(hours=HOURS)
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id),
            read_only=True,
        ) as session:
            keys = list(
                await session.scalars(
                    select(ApiKeyRecord).where(ApiKeyRecord.account_id == access.account_id)
                )
            )
            bucket = func.floor(func.extract("epoch", ApiRequestLogRecord.at - border) / 3600)
            recent = await session.execute(
                select(
                    bucket.label("bucket"),
                    func.count(),
                    func.count().filter(ApiRequestLogRecord.status >= 400),
                )
                .where(
                    ApiRequestLogRecord.account_id == access.account_id,
                    ApiRequestLogRecord.at >= border,
                )
                .group_by(bucket)
            )
            last_request = await session.scalar(
                select(func.max(ApiRequestLogRecord.at)).where(
                    ApiRequestLogRecord.account_id == access.account_id
                )
            )
            webhooks = await session.scalar(
                select(func.count()).where(
                    WebhookEndpointRecord.account_id == access.account_id,
                    WebhookEndpointRecord.enabled.is_(True),
                )
            )
            telegram = await session.get(TelegramConnectionRecord, access.account_id)
        active = sum(
            1 for key in keys if status_of(key.status, key.expires_at, now) is ApiKeyStatus.ACTIVE
        )
        hourly = [0] * HOURS
        requests = errors = 0
        for hour, count, failed in recent:
            requests += int(count)
            errors += int(failed)
            index = int(hour)
            if 0 <= index < HOURS:
                hourly[index] = int(count)
        return OverviewFacts(
            active_keys=active,
            requests_24h=requests,
            errors_24h=errors,
            webhook_endpoints=int(webhooks or 0),
            telegram_connected=telegram is not None and telegram.status != "disconnected",
            last_request_at=last_request,
            hourly=tuple(hourly),
        )


def _log(row: ApiRequestLogRecord) -> LogFacts:
    return LogFacts(
        id=row.id,
        at=row.at,
        method=row.method,
        path=row.path,
        status=row.status,
        duration_ms=row.duration_ms,
        key_id=row.key_id,
        key_name=row.key_name,
        ip=row.ip,
        error_code=row.error_code,
        request_id=row.request_id,
    )
