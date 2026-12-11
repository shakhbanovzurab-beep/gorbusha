"""The request's client as a route dependency: its address and its user agent."""

from typing import Annotated, Final

from fastapi import Header
from starlette.requests import Request

from gorbusha.core.web.rate_limit import client_address
from gorbusha.features.identity.application.client_facts import ClientFacts

MAX_USER_AGENT: Final = 512


def client_facts(
    request: Request, user_agent: Annotated[str | None, Header()] = None
) -> ClientFacts:
    """The client's address and user agent, for the sign-in log and the captcha."""
    return ClientFacts(client_address(request), (user_agent or "")[:MAX_USER_AGENT] or None)
