"""Creating, updating and revoking API keys (G5.1)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import (
    ApiEnvironment,
    ApiKeyStatus,
    ApiScope,
    RateLimitInvalidError,
    ScopeNotAllowedError,
    check_rate_limit,
    check_scopes,
    display_prefix,
    issue_secret,
    status_of,
)
from gorbusha.features.api_access.infrastructure.records import ApiKeyRecord

MAX_NAME = 120
MAX_EXPIRY_DAYS = 3650


@dataclass(frozen=True, slots=True)
class KeyDraft:
    """What a create or an update carries."""

    name: str
    scopes: list[ApiScope]
    environment: ApiEnvironment = ApiEnvironment.LIVE
    expires_in_days: int | None = None
    rate_limit_per_minute: int = 60


@dataclass(frozen=True, slots=True)
class KeyPatch:
    """The fields an update may change; `set_expiry` writes even a null."""

    name: str | None = None
    scopes: list[ApiScope] | None = None
    rate_limit_per_minute: int | None = None
    expires_in_days: int | None = None
    set_expiry: bool = False


@dataclass(frozen=True, slots=True)
class KeyFacts:
    """A key as the settings screen reads it; the secret is absent after creation."""

    id: UUID
    name: str
    prefix: str
    environment: str
    scopes: tuple[str, ...]
    status: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None
    rate_limit_per_minute: int
    request_count: int
    secret: str | None = None


class ApiKeys:
    """The account's keys; every operation is scoped and checked against its kind."""

    def __init__(
        self,
        transactions: HomeTransactions,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._clock = clock

    async def all(self, access: ApiAccess) -> tuple[KeyFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(ApiKeyRecord)
                    .where(ApiKeyRecord.account_id == access.account_id)
                    .order_by(ApiKeyRecord.created_at.desc())
                )
            )
        return tuple(_facts(row, self._clock()) for row in rows)

    async def create(self, access: ApiAccess, draft: KeyDraft) -> KeyFacts:
        """Insert a key and return its one and only copy of the secret."""
        if draft.environment is ApiEnvironment.TEST:
            raise AppError("test_environment_unavailable", HTTPStatus.UNPROCESSABLE_ENTITY)
        name = _name(draft.name)
        scopes = _scopes(access, draft.scopes)
        rate = _rate(draft.rate_limit_per_minute)
        issued = issue_secret(draft.environment, access.kind.value)
        now = self._clock()
        record = ApiKeyRecord(
            id=new_id(),
            account_id=access.account_id,
            name=name,
            prefix=issued.prefix,
            secret_hash=issued.digest,
            environment=draft.environment.value,
            scopes=sorted(scope.value for scope in scopes),
            created_by=access.user_id,
            created_at=now,
            expires_at=_expiry(now, draft.expires_in_days),
            rate_limit_per_minute=rate,
        )
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            session.add(record)
        return _facts(record, now, secret=issued.secret)

    async def update(self, access: ApiAccess, key_id: UUID, patch: KeyPatch) -> KeyFacts:
        """Change an active key; a revoked or expired one stays as it is."""
        now = self._clock()
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            record = await _key(session, access.account_id, key_id, lock=True)
            if status_of(record.status, record.expires_at, now) is not ApiKeyStatus.ACTIVE:
                raise AppError("api_key_not_active", HTTPStatus.CONFLICT)
            if patch.name is not None:
                record.name = _name(patch.name)
            if patch.scopes is not None:
                record.scopes = sorted(scope.value for scope in _scopes(access, patch.scopes))
            if patch.rate_limit_per_minute is not None:
                record.rate_limit_per_minute = _rate(patch.rate_limit_per_minute)
            if patch.set_expiry:
                record.expires_at = _expiry(now, patch.expires_in_days)
        return _facts(record, now)

    async def revoke(self, access: ApiAccess, key_id: UUID) -> KeyFacts:
        now = self._clock()
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            record = await _key(session, access.account_id, key_id, lock=True)
            record.status = ApiKeyStatus.REVOKED.value
        return _facts(record, now)

    async def delete(self, access: ApiAccess, key_id: UUID) -> None:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            record = await _key(session, access.account_id, key_id, lock=True)
            await session.delete(record)


async def _key(
    session: AsyncSession, account_id: UUID, key_id: UUID, *, lock: bool = False
) -> ApiKeyRecord:
    statement = select(ApiKeyRecord).where(
        ApiKeyRecord.id == key_id, ApiKeyRecord.account_id == account_id
    )
    if lock:
        statement = statement.with_for_update()
    record = await session.scalar(statement)
    if record is None:
        raise AppError("api_key_not_found", HTTPStatus.NOT_FOUND)
    return record


def _facts(record: ApiKeyRecord, now: datetime, secret: str | None = None) -> KeyFacts:
    return KeyFacts(
        id=record.id,
        name=record.name,
        prefix=display_prefix(record.prefix),
        environment=record.environment,
        scopes=tuple(record.scopes),
        status=status_of(record.status, record.expires_at, now).value,
        created_at=record.created_at,
        last_used_at=record.last_used_at,
        expires_at=record.expires_at,
        rate_limit_per_minute=record.rate_limit_per_minute,
        request_count=record.request_count,
        secret=secret,
    )


def _name(value: str) -> str:
    name = value.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise AppError("api_key_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return name


def _scopes(access: ApiAccess, values: list[ApiScope]) -> frozenset[ApiScope]:
    try:
        return check_scopes(access.kind.value, values)
    except ScopeNotAllowedError as error:
        raise AppError("scope_not_allowed", HTTPStatus.UNPROCESSABLE_ENTITY) from error


def _rate(value: int) -> int:
    try:
        return check_rate_limit(value)
    except RateLimitInvalidError as error:
        raise AppError("rate_limit_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error


def _expiry(now: datetime, days: int | None) -> datetime | None:
    if days is None:
        return None
    if not 1 <= days <= MAX_EXPIRY_DAYS:
        raise AppError("api_key_expiry_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return now + timedelta(days=days)
