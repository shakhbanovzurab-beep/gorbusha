"""The cabinet's password-change route (identity plan §3.4)."""

from datetime import timedelta
from typing import Annotated, Final

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.identity.application.client_facts import ClientFacts
from gorbusha.features.identity.application.passwords import Passwords
from gorbusha.features.identity.channels.http.client_facts import client_facts
from gorbusha.features.identity.channels.http.cookies import CookiePolicy, set_session_cookies
from gorbusha.features.identity.channels.http.native_models import TokenResponse
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.identity.domain.sessions import new_csrf_token

CHANGE_LIMIT: Final = RateLimit("identity.password_change", 5, timedelta(minutes=1), 5)


class ChangeRequest(BaseModel):
    """The current password (none for an account without one) and the new one."""

    model_config = ConfigDict(extra="forbid")

    current_password: Annotated[str | None, Field(max_length=256)] = None
    new_password: Annotated[str, Field(min_length=1, max_length=256)]


def build_password_router(
    passwords: Passwords, ports: PortDirectory, limiter: RateLimiter, cookies: CookiePolicy
) -> APIRouter:
    """The password-change route."""
    router = APIRouter(tags=["auth"])
    signed_in = bearer_principal(ports)

    @router.post("/v1/me/password", dependencies=[Depends(rate_limited(limiter, CHANGE_LIMIT))])
    async def change(
        body: ChangeRequest,
        response: Response,
        principal: Annotated[Principal, Depends(signed_in)],
        client: Annotated[ClientFacts, Depends(client_facts)],
    ) -> TokenResponse:
        """Change the password; other sessions end, this one continues with new tokens."""
        tokens = await passwords.change(principal, body.current_password, body.new_password, client)
        csrf_token = new_csrf_token()
        set_session_cookies(response, cookies, tokens.refresh_token, csrf_token)
        return TokenResponse(
            access_token=tokens.access_token, expires_in=tokens.expires_in, csrf_token=csrf_token
        )

    return router
