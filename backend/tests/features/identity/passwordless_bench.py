"""Sign-in without a password over the slot: social doubles and the emailed code (ADR 0048)."""

from collections.abc import Mapping

from fastapi import APIRouter
from prometheus_client import CollectorRegistry
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.email.port import EmailPort
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.features.identity.application.email_sign_in import EmailSignIn, EmailSignInServices
from gorbusha.features.identity.application.sessions import Sessions
from gorbusha.features.identity.application.social import SocialServices, SocialSignIn
from gorbusha.features.identity.application.social_accounts import (
    SocialAccounts,
    SocialAccountServices,
)
from gorbusha.features.identity.channels.http.cookies import CookiePolicy
from gorbusha.features.identity.channels.http.email_sign_in import build_email_sign_in_router
from gorbusha.features.identity.channels.http.social import build_social_router
from gorbusha.features.identity.channels.http.social_finish import build_social_finish_router
from gorbusha.features.identity.channels.http.social_widgets import build_social_widgets_router
from gorbusha.features.identity.contracts import IDENTITY_EVENTS
from gorbusha.features.identity.domain.social import Provider
from gorbusha.features.identity.infrastructure.captcha import Captcha
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.email_challenges import (
    ChallengeSeals,
    ChallengeStates,
)
from gorbusha.features.identity.infrastructure.sign_in_failures import SignInFailures
from gorbusha.features.identity.infrastructure.social.base import SocialProvider
from gorbusha.features.identity.infrastructure.social.consent_tickets import ConsentTickets
from gorbusha.features.identity.infrastructure.social.flows import SocialStates
from gorbusha.features.identity.settings import TokenKey

DIRECTORY_KEY = b"directory-key-of-the-tests-32-bytes!"
SIGNING_KEYS = (TokenKey("k1", SecretStr("signing-key-of-the-identity-tests-32b")),)
COOKIES = CookiePolicy(secure=True, domain=None)


def passwordless_routers(
    transactions: HomeTransactions,
    valkey: Redis,
    accounts_of: tuple[Directory, Sessions],
    doubles: tuple[Mapping[Provider, SocialProvider], Captcha, EmailPort],
) -> tuple[APIRouter, ...]:
    """Social sign-in through the provider doubles and sign-in by code, sharing consent tickets."""
    directory, sessions = accounts_of
    providers, captcha, email = doubles
    signing = SIGNING_KEYS[0].secret.get_secret_value().encode()
    states = SocialStates(valkey)
    consent = ConsentTickets(signing)
    limiter = RateLimiter(valkey, KeyValueMetrics(CollectorRegistry()))
    social = SocialSignIn(
        SocialServices(
            transactions=transactions, directory=directory, states=states, consent=consent,
            providers=dict(providers), state_key=b"social-state-key-of-the-tests-32b",
            directory_key=DIRECTORY_KEY, base_url="https://gorbusha.example",
        )
    )  # fmt: skip
    accounts = SocialAccounts(
        SocialAccountServices(
            transactions=transactions, directory=directory, states=states, consent=consent,
            sessions=sessions, outbox=EventOutbox(EventTypes(list(IDENTITY_EVENTS))),
            directory_key=DIRECTORY_KEY,
        )
    )  # fmt: skip
    by_code = EmailSignIn(
        EmailSignInServices(
            transactions=transactions, directory=directory, seals=ChallengeSeals(signing),
            states=ChallengeStates(valkey), consent=consent, captcha=captcha,
            failures=SignInFailures(valkey), limiter=limiter, email=email, sessions=sessions,
            directory_key=DIRECTORY_KEY,
        )
    )  # fmt: skip
    widget_ids = {Provider.YANDEX: "yandex-client", Provider.GOOGLE: "google-client"}
    return (
        build_social_router(social, limiter, widget_ids),
        build_social_finish_router(accounts, limiter, COOKIES),
        build_social_widgets_router(social, limiter),
        build_email_sign_in_router(by_code, limiter, COOKIES),
    )
