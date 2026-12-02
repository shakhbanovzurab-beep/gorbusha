"""The key, scope and rate limit of a machine call at `/v1/open` (G5.2-G5.4)."""

import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Final, Protocol

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.rate_limits import RateDecision, RateLimit
from gorbusha.features.api_access.application.authentication import (
    ApiKeyAuthenticator,
    ApiKeyPrincipal,
)
from gorbusha.features.api_access.application.logs import ApiLogs
from gorbusha.features.api_access.domain.keys import ApiScope

ScopeDependency = Callable[..., Awaitable[ApiKeyPrincipal]]
MINUTE: Final = timedelta(minutes=1)
BEARER: Final = HTTPBearer(
    auto_error=False,
    description="Scoped API key: `Authorization: Bearer sk_live_…`.",
)


class Limited(Protocol):
    """The process's GCRA limiter."""

    async def check(self, limit: RateLimit, subject: str) -> RateDecision:
        """Take one unit from the subject's allowance."""
        ...


@dataclass(frozen=True, slots=True)
class OpenGuard:
    """What every open route shares: the key resolver, the log and the limiter."""

    authenticator: ApiKeyAuthenticator
    logs: ApiLogs
    limiter: Limited


def require_scope(guard: OpenGuard, scope: ApiScope) -> ScopeDependency:
    """The key's account when the key carries this scope and is under its rate limit."""

    async def dependency(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)] = None,
    ) -> ApiKeyPrincipal:
        authorization = None if credentials is None else f"Bearer {credentials.credentials}"
        principal = await guard.authenticator.authenticate(authorization)
        request.state.api_key = principal
        request.state.api_started = time.perf_counter()
        decision = await guard.limiter.check(
            RateLimit(
                "api_key",
                principal.rate_limit_per_minute,
                MINUTE,
                principal.rate_limit_per_minute,
            ),
            str(principal.key_id),
        )
        if not decision.allowed:
            wait = max(1, math.ceil(decision.retry_after.total_seconds()))
            raise HTTPException(
                HTTPStatus.TOO_MANY_REQUESTS,
                detail="rate_limited",
                headers={"Retry-After": str(wait)},
            )
        if scope.value not in principal.scopes:
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        return principal

    return dependency
