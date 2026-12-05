"""Registration routes of the cabinet: `/v1/auth/register*` (identity plan §3.4).

Class `web`: no shipped client calls them, so they follow v2's contract — snake_case,
the ADR 0008 envelope, codes the cabinet translates. A confirmed registration is signed
in at once: `verify` answers with the session and sets its cookies, as sign-in does.
"""

from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, ConfigDict, Field
from starlette.requests import Request
from starlette.responses import Response

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.web.rate_limit import client_address, rate_limited
from gorbusha.features.identity.application.registration import (
    ClientFacts,
    Registration,
    RegistrationForm,
    RegistrationStarted,
)
from gorbusha.features.identity.application.verification import Verification
from gorbusha.features.identity.channels.http.cookies import CookiePolicy, set_session_cookies
from gorbusha.features.identity.domain.company import CompanyFacts
from gorbusha.features.identity.domain.registration import RegistrationConsents
from gorbusha.features.identity.domain.sessions import new_csrf_token

COMPANY_LIMIT: Final = RateLimit("identity.register_company", 20, timedelta(minutes=1), 20)
REGISTER_LIMIT: Final = RateLimit("identity.register", 5, timedelta(minutes=1), 5)
VERIFY_LIMIT: Final = RateLimit("identity.register_verify", 10, timedelta(minutes=1), 10)
RESEND_LIMIT: Final = RateLimit("identity.register_resend", 5, timedelta(minutes=1), 5)
MAX_USER_AGENT: Final = 512


class Consents(BaseModel):
    """The consents of the registration form; personal data is required."""

    model_config = ConfigDict(extra="forbid")

    personal_data: bool
    # Обязательно для дома РФ (nfr-14): без него ни одна функция Gorbusha не работает.
    cross_border: bool = False
    marketing: bool = False


class RegistrationRequest(BaseModel):
    """A new legal-entity account: the role, INN, address, a password and where they live."""

    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=1, max_length=256)]
    full_name: Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]
    # Только магазин регистрируется сам; поставщика заводит оператор в админ-панели.
    account_kind: Annotated[str, Field(pattern=r"^store$")]
    inn: Annotated[str, Field(pattern=r"^(?:[0-9]{10}|[0-9]{12})$")]
    phone: Annotated[str, Field(max_length=40)] = ""
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$", description="ISO 3166-1 alpha-2.")]
    language: Annotated[str, Field(min_length=2, max_length=16)]
    consents: Consents
    captcha_token: Annotated[str | None, Field(max_length=4096)] = None
    timezone: Annotated[
        str | None, Field(max_length=64, description="The browser's IANA zone; unknown is ignored.")
    ] = None


class RegistrationStartedResponse(BaseModel):
    """The id to confirm the code with, and when another code may be asked for."""

    registration_id: UUID
    resend_after_seconds: int


class CompanyLookupAnswer(BaseModel):
    """The registry's public facts for the INN, as the form shows them."""

    name: str
    legal_name: str
    inn: str
    kpp: str
    ogrn: str
    address: str
    city: str
    contact_name: str
    status: str


class VerifyRequest(BaseModel):
    """The code mailed to the address, with the id of the registration it belongs to."""

    model_config = ConfigDict(extra="forbid")

    registration_id: UUID
    code: Annotated[str, Field(pattern=r"^[0-9]{6}$")]


class ResendRequest(BaseModel):
    """The registration to mail a new code for."""

    model_config = ConfigDict(extra="forbid")

    registration_id: UUID


class AccountCreatedResponse(BaseModel):
    """The pending account the confirmed registration created, signed in at sign-in."""

    user_id: UUID
    account_id: UUID
    account_kind: str
    payment_required: bool = True
    access_token: str
    expires_in: int
    token_type: str = Field(default="Bearer")
    csrf_token: str


def client_facts(
    request: Request, user_agent: Annotated[str | None, Header()] = None
) -> ClientFacts:
    """The client's address and user agent, for the consent journal and the captcha."""
    return ClientFacts(client_address(request), (user_agent or "")[:MAX_USER_AGENT] or None)


def build_registration_router(
    registration: Registration,
    verification: Verification,
    limiter: RateLimiter,
    cookies: CookiePolicy,
) -> APIRouter:
    """The three registration routes."""
    router = APIRouter(prefix="/v1/auth/register", tags=["auth"])

    @router.get("/company", dependencies=[Depends(rate_limited(limiter, COMPANY_LIMIT))])
    async def company(
        inn: Annotated[str, Query(pattern=r"^(?:[0-9]{10}|[0-9]{12})$")],
    ) -> CompanyLookupAnswer:
        """Resolve the company behind an INN for the form's autofill."""
        return _company_answer(await registration.company(inn))

    @router.post(
        "",
        status_code=HTTPStatus.ACCEPTED,
        dependencies=[Depends(rate_limited(limiter, REGISTER_LIMIT))],
    )
    async def register(
        body: RegistrationRequest, client: Annotated[ClientFacts, Depends(client_facts)]
    ) -> RegistrationStartedResponse:
        """Mail a 6-digit code to the address; the answer is the same for a taken address."""
        return _started(await registration.start(_form(body), client))

    @router.post(
        "/verify",
        status_code=HTTPStatus.CREATED,
        dependencies=[Depends(rate_limited(limiter, VERIFY_LIMIT))],
    )
    async def verify(
        body: VerifyRequest,
        response: Response,
        client: Annotated[ClientFacts, Depends(client_facts)],
    ) -> AccountCreatedResponse:
        """Create the account and sign it in when the code is right; five wrong codes end
        the registration."""
        verified = await verification.confirm(body.registration_id, body.code, client)
        csrf_token = new_csrf_token()
        set_session_cookies(response, cookies, verified.tokens.refresh_token, csrf_token)
        return AccountCreatedResponse(
            user_id=verified.user_id,
            account_id=verified.account_id,
            account_kind=verified.account_kind.value,
            access_token=verified.tokens.access_token,
            expires_in=verified.tokens.expires_in,
            csrf_token=csrf_token,
        )

    @router.post(
        "/resend",
        status_code=HTTPStatus.ACCEPTED,
        dependencies=[Depends(rate_limited(limiter, RESEND_LIMIT))],
    )
    async def resend(body: ResendRequest) -> RegistrationStartedResponse:
        """Mail a new code: three at most, a minute apart; earlier codes stop working."""
        return _started(await registration.resend(body.registration_id))

    return router


def _form(body: RegistrationRequest) -> RegistrationForm:
    return RegistrationForm(
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        account_kind=body.account_kind,
        inn=body.inn,
        phone=body.phone,
        country=body.country,
        language=body.language,
        consents=RegistrationConsents(
            personal_data=body.consents.personal_data,
            cross_border=body.consents.cross_border,
            marketing=body.consents.marketing,
        ),
        captcha_token=body.captcha_token,
        timezone=body.timezone,
    )


def _company_answer(found: CompanyFacts) -> CompanyLookupAnswer:
    return CompanyLookupAnswer(
        name=found.name,
        legal_name=found.legal_name,
        inn=found.inn,
        kpp=found.kpp,
        ogrn=found.ogrn,
        address=found.address,
        city=found.city,
        contact_name=found.contact_name,
        status=found.status,
    )


def _started(started: RegistrationStarted) -> RegistrationStartedResponse:
    return RegistrationStartedResponse(
        registration_id=started.registration_id,
        resend_after_seconds=int(started.resend_after.total_seconds()),
    )
