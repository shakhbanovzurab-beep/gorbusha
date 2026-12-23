"""The identity slice as composition sees it (identity plan §3.1).

Built in every role: the API serves sign-in, the workers run the sweeps, and the scheduler
queues them. The password pool and the captcha client open and close with the process.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Final

from fastapi import APIRouter

from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts, combine_parts
from gorbusha.features.identity.admin_wiring import admin_parts
from gorbusha.features.identity.application.account_cards import AccountCards
from gorbusha.features.identity.application.appearance import Appearances
from gorbusha.features.identity.application.authentication import TokenAuthenticator
from gorbusha.features.identity.application.deletion import DeletionWindow
from gorbusha.features.identity.application.desktop import DesktopSignIn
from gorbusha.features.identity.application.devices import Devices
from gorbusha.features.identity.application.native_me import NativeMe
from gorbusha.features.identity.application.passwords import Passwords, PasswordServices
from gorbusha.features.identity.application.profile import AVATAR_PREFIX, Profiles
from gorbusha.features.identity.application.sessions import Sessions
from gorbusha.features.identity.application.sign_in import SignIn, SignInServices
from gorbusha.features.identity.channels.agent_admin import ADMIN_PEOPLE_TOOLS
from gorbusha.features.identity.channels.agent_tools import ACCOUNT_TOOLS, account_tools
from gorbusha.features.identity.channels.http.appearance import build_appearance_router
from gorbusha.features.identity.channels.http.cookies import CookiePolicy
from gorbusha.features.identity.channels.http.desktop import build_desktop_router
from gorbusha.features.identity.channels.http.devices import build_devices_router
from gorbusha.features.identity.channels.http.me import build_me_router
from gorbusha.features.identity.channels.http.passwords import build_password_router
from gorbusha.features.identity.channels.http.sessions import SessionRoutes, build_session_router
from gorbusha.features.identity.channels.subscriptions import SUBSCRIPTIONS
from gorbusha.features.identity.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AUTHENTICATOR,
    CONSENT_READER,
    IDENTITY_EVENTS,
)
from gorbusha.features.identity.contracts.account_opening import ACCOUNT_OPENER
from gorbusha.features.identity.contracts.avatars import AVATAR_URLS
from gorbusha.features.identity.contracts.person_accounts import PERSON_ACCOUNTS
from gorbusha.features.identity.deletion_wiring import deletion_parts
from gorbusha.features.identity.domain.export import EXPORT_PREFIX
from gorbusha.features.identity.export_wiring import export_parts
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.appearance_records import APPEARANCE_MODELS
from gorbusha.features.identity.infrastructure.captcha import Captcha, open_captcha
from gorbusha.features.identity.infrastructure.consents import ConsentJournal
from gorbusha.features.identity.infrastructure.deletion_records import DELETION_MODELS
from gorbusha.features.identity.infrastructure.desktop_codes import DesktopCodes
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.export_records import EXPORT_MODELS
from gorbusha.features.identity.infrastructure.operator_records import OPERATOR_MODELS
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.infrastructure.records import IDENTITY_MODELS
from gorbusha.features.identity.infrastructure.session_records import SESSION_MODELS
from gorbusha.features.identity.infrastructure.token_codec import TokenCodec
from gorbusha.features.identity.objectives import IDENTITY_MONITORS, SIGN_IN_OBJECTIVES
from gorbusha.features.identity.settings import IdentitySettings, identity_secrets_safe

# Что identity хранит о человеке и что с этим делает стирание (§14 п. 7, ADR 0045 п. 7).
IDENTITY_ACCOUNT_DATA: Final = AccountDataSpec(
    owner="identity",
    tables=(
        # Аккаунт обезличивается, а не удаляется: на него ссылаются денежные строки (402-ФЗ).
        TableCoverage("users", Treatment.KEEP_BY_LAW),
        TableCoverage("user_consents", Treatment.ERASE),
        TableCoverage("directory_entries", Treatment.ERASE),
        TableCoverage("refresh_sessions", Treatment.ERASE),
        TableCoverage("login_events", Treatment.ERASE),
        # Журнал удаления уходит в последней транзакции саги.
        TableCoverage("account_deletions", Treatment.ERASE),
        TableCoverage("data_export_jobs", Treatment.ERASE),
        TableCoverage("user_appearance", Treatment.ERASE),
        # Журнал переноса — запись о нём; уходит через 30 дней после конца.
    ),
    prefixes=(AVATAR_PREFIX, EXPORT_PREFIX),
)


def _runtime(services: CoreServices) -> tuple[IdentitySettings, Directory, PasswordHasher]:
    settings = services.settings.features.get(IdentitySettings)
    return (
        settings,
        Directory(services.transactions, services.cache),
        PasswordHasher(settings.identity_password_hash_rounds),
    )


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Open the password pool and the captcha; build the routes, the sweeps and the ports."""
    settings, directory, hasher = _runtime(services)
    keys = settings.token_keys()
    codec = TokenCodec(keys)
    directory_key = settings.identity_directory_hmac_key.get_secret_value().encode()
    cookies = CookiePolicy(settings.identity_cookie_secure, settings.identity_cookie_domain)
    sessions = Sessions(
        services.transactions, codec, keys[0].secret.get_secret_value().encode(),
        DeletionWindow(services.outbox),
    )  # fmt: skip
    try:
        async with open_captcha(
            settings.identity_turnstile_secret_key,
            services.settings.email.public_base_url.host,
            services.valkey,
        ) as captcha:
            sign_in = SignIn(
                SignInServices(
                    transactions=services.transactions, directory=directory,
                    hasher=hasher, captcha=captcha,
                    sessions=sessions, directory_key=directory_key,
                )
            )  # fmt: skip
            markers = AccountMarkers(services.valkey)
            authenticator = TokenAuthenticator(codec, markers)
            journal = ConsentJournal()
            profiles = Profiles(services.transactions, journal, services.objects, services.outbox)
            passwords = Passwords(
                PasswordServices(
                    transactions=services.transactions, hasher=hasher, markers=markers,
                    outbox=services.outbox, sessions=sessions,
                )
            )  # fmt: skip
            main = FeatureParts(
                http_routers=_account_routers(
                    services,
                    _AccountRouting(sign_in, passwords, sessions, markers, cookies, profiles),
                ),
                task_handlers=task_handlers(services.transactions, directory, services.registry),
                subscriptions=SUBSCRIPTIONS,
                periodic_jobs=PERIODIC_JOBS,
                agent_tools=account_tools(services.transactions, profiles),
                provides=(
                    AUTHENTICATOR.bind(authenticator),
                    CONSENT_READER.bind(journal),
                    ACCOUNT_PROFILE_READER.bind(profiles),
                    AVATAR_URLS.bind(profiles),
                ),
            )
            extra = _account_data_parts(
                services, (directory, directory_key), markers, (hasher, cookies, passwords, captcha)
            )
            yield combine_parts([main, *extra])
    finally:
        hasher.close()


def _account_data_parts(
    services: CoreServices,
    directory: tuple[Directory, bytes],
    markers: AccountMarkers,
    access: tuple[PasswordHasher, CookiePolicy, Passwords, Captcha],
) -> list[FeatureParts]:
    """Deletion, export and the admin: the parts built on the account data."""
    lookup = directory[0]
    return [
        deletion_parts(services, lookup, markers, (access[0], access[1])),
        export_parts(services),
        admin_parts(services, directory, markers, access),
    ]


@dataclass(frozen=True, slots=True)
class _AccountRouting:
    """What the account routes share."""

    sign_in: SignIn
    passwords: Passwords
    sessions: Sessions
    markers: AccountMarkers
    cookies: CookiePolicy
    profiles: Profiles


def _account_routers(services: CoreServices, routing: _AccountRouting) -> tuple[APIRouter, ...]:
    """The routes of sign-in, the profile, passwords, desktop sign-in and devices."""
    desktop = DesktopSignIn(services.transactions, DesktopCodes(services.valkey), routing.sessions)
    devices = Devices(services.transactions, routing.markers, services.outbox)
    limiter, ports = services.rate_limiter, services.ports
    native_me = NativeMe(services.transactions, ports, routing.profiles)
    return (
        build_session_router(
            SessionRoutes(
                sign_in=routing.sign_in,
                sessions=routing.sessions,
                me=native_me,
                ports=ports,
                limiter=limiter,
                cookies=routing.cookies,
            )
        ),
        build_me_router(routing.profiles, AccountCards(services.transactions, ports), ports),
        build_appearance_router(Appearances(services.transactions), ports, limiter),
        build_password_router(routing.passwords, ports, limiter, routing.cookies),
        build_desktop_router(desktop, ports, limiter),
        build_devices_router(devices, ports),
    )


IDENTITY: Final = FeatureModule(
    name="identity",
    build=build,
    models=(
        *IDENTITY_MODELS,
        *SESSION_MODELS,
        *DELETION_MODELS,
        *EXPORT_MODELS,
        *OPERATOR_MODELS,
        *APPEARANCE_MODELS,
    ),
    events=IDENTITY_EVENTS,
    production_checks=(identity_secrets_safe,),
    settings=(IdentitySettings,),
    account_data=(IDENTITY_ACCOUNT_DATA,),
    agent_tools=(*ACCOUNT_TOOLS, *ADMIN_PEOPLE_TOOLS),
    objectives=SIGN_IN_OBJECTIVES,
    monitors=IDENTITY_MONITORS,
    requires=(ACCOUNT_OPENER, PERSON_ACCOUNTS),
)
