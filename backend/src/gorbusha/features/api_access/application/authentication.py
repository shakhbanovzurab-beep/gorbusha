"""Turning a presented `sk_…` secret into its account (G5.1).

The key lives in one of the two homes; the token does not name it, so the lookup tries the
homes in turn through the owner's SECURITY DEFINER function. A wrong secret, a revoked key,
an expired key and a frozen account are different refusals because the operator sees them
in the log. Each accepted call touches the key in its account's scope.
"""

import hmac
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import text, update

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.domain.keys import (
    ApiEnvironment,
    ApiKeyStatus,
    digest_of,
    prefix_of,
    status_of,
)
from gorbusha.features.api_access.infrastructure.records import ApiKeyRecord
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
)

BEARER: Final = "Bearer "
LOOKUP: Final = text(
    "SELECT key_id, account_id, secret_hash, environment, scopes, status, expires_at, "
    "rate_limit_per_minute, last_used_at, request_count, created_by "
    "FROM api_access_key_by_prefix(:prefix)"
)


@dataclass(frozen=True, slots=True)
class ApiKeyPrincipal:
    """The key and account a machine call acts for."""

    home: Home
    key_id: UUID
    account_id: UUID
    kind: AccountKind
    scopes: frozenset[str]
    rate_limit_per_minute: int
    created_by: UUID
    key_name: str


@dataclass(frozen=True, slots=True)
class _Found:
    home: Home
    key_id: UUID
    account_id: UUID
    secret_hash: str
    status: str
    environment: str
    expires_at: datetime | None
    scopes: tuple[str, ...]
    rate_limit: int
    created_by: UUID


class ApiKeyAuthenticator:
    """Finds a key by its prefix and checks the presented secret in constant time."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ports: PortDirectory,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._clock = clock

    async def authenticate(self, authorization: str | None) -> ApiKeyPrincipal:
        """The key's account, or the refusal the external caller reads."""
        if authorization is None or not authorization.startswith(BEARER):
            raise AppError("missing_api_key", HTTPStatus.UNAUTHORIZED)
        secret = authorization.removeprefix(BEARER).strip()
        found = await self._find(secret)
        if found is None:
            raise AppError("invalid_api_key", HTTPStatus.UNAUTHORIZED)
        if not hmac.compare_digest(found.secret_hash, digest_of(secret)):
            raise AppError("invalid_api_key", HTTPStatus.UNAUTHORIZED)
        status = status_of(found.status, found.expires_at, self._clock())
        if status is ApiKeyStatus.REVOKED:
            raise AppError("revoked_api_key", HTTPStatus.FORBIDDEN)
        if status is ApiKeyStatus.EXPIRED:
            raise AppError("expired_api_key", HTTPStatus.FORBIDDEN)
        if found.environment == ApiEnvironment.TEST.value:
            raise AppError("test_environment_unavailable", HTTPStatus.FORBIDDEN)
        account = await self._account(found)
        if account is None or account.status is not AccountStatus.ACTIVE:
            raise AppError("account_blocked", HTTPStatus.FORBIDDEN)
        name = await self._touch(found)
        return ApiKeyPrincipal(
            home=found.home,
            key_id=found.key_id,
            account_id=found.account_id,
            kind=account.kind,
            scopes=frozenset(found.scopes),
            rate_limit_per_minute=found.rate_limit,
            created_by=found.created_by,
            key_name=name or "Ключ",
        )

    async def _find(self, secret: str) -> _Found | None:
        prefix = prefix_of(secret)
        for home in active_homes():
            async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
                row = (await session.execute(LOOKUP, {"prefix": prefix})).mappings().one_or_none()
            if row is not None:
                return _Found(
                    home=home,
                    key_id=row["key_id"],
                    account_id=row["account_id"],
                    secret_hash=row["secret_hash"],
                    status=row["status"],
                    environment=row["environment"],
                    expires_at=row["expires_at"],
                    scopes=tuple(row["scopes"]),
                    rate_limit=row["rate_limit_per_minute"],
                    created_by=row["created_by"],
                )
        return None

    async def _account(self, found: _Found) -> PublicAccount | None:
        async with self._transactions.begin(TenancyScope(found.home), read_only=True) as session:
            return await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(
                session, found.account_id
            )

    async def _touch(self, found: _Found) -> str | None:
        async with self._transactions.begin(
            TenancyScope(found.home, org_id=found.account_id)
        ) as session:
            return await session.scalar(
                update(ApiKeyRecord)
                .where(ApiKeyRecord.id == found.key_id)
                .values(
                    last_used_at=self._clock(),
                    request_count=ApiKeyRecord.request_count + 1,
                )
                .returning(ApiKeyRecord.name)
            )
