"""The scope a machine call needs at `/v1/open` (G5.2)."""

from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Annotated

from fastapi import Header

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.api_access.application.authentication import (
    ApiKeyAuthenticator,
    ApiKeyPrincipal,
)
from gorbusha.features.api_access.domain.keys import ApiScope

ScopeDependency = Callable[..., Awaitable[ApiKeyPrincipal]]


def require_scope(authenticator: ApiKeyAuthenticator, scope: ApiScope) -> ScopeDependency:
    """The key's account when the key carries this scope; otherwise 401 or 403."""

    async def dependency(
        authorization: Annotated[str | None, Header()] = None,
    ) -> ApiKeyPrincipal:
        principal = await authenticator.authenticate(authorization)
        if scope.value not in principal.scopes:
            raise AppError("scope_denied", HTTPStatus.FORBIDDEN)
        return principal

    return dependency
