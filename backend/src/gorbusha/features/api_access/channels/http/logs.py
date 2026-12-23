"""The API settings overview and request journal (G5.4)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.access import ApiAccess
from gorbusha.features.api_access.application.logs import ApiLogs, LogFacts
from gorbusha.features.api_access.channels.http.access import require_team


class OverviewOut(BaseModel):
    active_keys: int
    requests_24h: int
    errors_24h: int
    webhook_endpoints: int
    telegram_connected: bool
    last_request_at: datetime | None
    hourly: list[int]


class LogOut(BaseModel):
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


class LogTotalsOut(BaseModel):
    requests: int
    errors: int


class LogPageOut(BaseModel):
    items: list[LogOut]
    totals: LogTotalsOut


def log_out(facts: LogFacts) -> LogOut:
    return LogOut(
        id=facts.id,
        at=facts.at,
        method=facts.method,
        path=facts.path,
        status=facts.status,
        duration_ms=facts.duration_ms,
        key_id=facts.key_id,
        key_name=facts.key_name,
        ip=facts.ip,
        error_code=facts.error_code,
        request_id=facts.request_id,
    )


def build_logs_router(logs: ApiLogs, transactions: Transactions, ports: PortDirectory) -> APIRouter:
    """The account's external activity; every route needs `team`."""
    router = APIRouter(prefix="/v1/api-access/{account}", tags=["api-access"])
    dependency = require_team(transactions, ports)

    @router.get("/overview")
    async def overview(
        access: Annotated[ApiAccess, Depends(dependency)],
    ) -> OverviewOut:
        """Keys, calls, errors, webhooks and Telegram in one answer."""
        facts = await logs.overview(access)
        return OverviewOut(
            active_keys=facts.active_keys,
            requests_24h=facts.requests_24h,
            errors_24h=facts.errors_24h,
            webhook_endpoints=facts.webhook_endpoints,
            telegram_connected=facts.telegram_connected,
            last_request_at=facts.last_request_at,
            hourly=list(facts.hourly),
        )

    @router.get("/logs")
    async def request_log(
        access: Annotated[ApiAccess, Depends(dependency)],
        key_id: UUID | None = None,
        status: Literal["all", "success", "error"] = "all",
        q: Annotated[str | None, Query(max_length=200)] = None,
    ) -> LogPageOut:
        """The last 100 calls by key, outcome or search; totals cover the whole journal."""
        page = await logs.page(
            access,
            key_id=key_id,
            status=None if status == "all" else status,
            query=q,
        )
        return LogPageOut(
            items=[log_out(item) for item in page.items],
            totals=LogTotalsOut(requests=page.requests, errors=page.errors),
        )

    return router
