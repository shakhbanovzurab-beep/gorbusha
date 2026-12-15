"""Building the admin panel's backend for the process: the session, the gate, the routes."""

from uuid import UUID

from gorbusha.core.features import CoreServices, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.features.identity.application.account_counts import AccountCountsReader
from gorbusha.features.identity.application.account_states import AccountStates
from gorbusha.features.identity.application.admin_access import AdminAccess, AdminCredentials
from gorbusha.features.identity.application.admin_accounts import AdminAccounts
from gorbusha.features.identity.application.admin_deletion import AdminDeletions
from gorbusha.features.identity.application.admin_users import AdminUsers
from gorbusha.features.identity.application.erasure import ERASE_ACCOUNT
from gorbusha.features.identity.application.operator_journal import OperatorJournal
from gorbusha.features.identity.application.passwords import Passwords
from gorbusha.features.identity.channels.agent_admin import admin_people_tools
from gorbusha.features.identity.channels.http.admin_accounts import build_admin_accounts_router
from gorbusha.features.identity.channels.http.admin_session import build_admin_session_router
from gorbusha.features.identity.channels.http.admin_users import build_admin_users_router
from gorbusha.features.identity.channels.http.cookies import CookiePolicy
from gorbusha.features.identity.contracts import ADMIN_GATE, OPERATOR_AUDIT
from gorbusha.features.identity.contracts.accounts import ACCOUNT_COUNTS
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.admin_sessions import AdminSessions
from gorbusha.features.identity.infrastructure.captcha import Captcha
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher
from gorbusha.features.identity.settings import IdentitySettings


def admin_parts(
    services: CoreServices,
    directory: tuple[Directory, bytes],
    markers: AccountMarkers,
    access: tuple[PasswordHasher, CookiePolicy, Passwords, Captcha],
) -> FeatureParts:
    """What the admin adds to identity's parts; `directory` comes with its address key."""
    hasher, cookies, passwords, captcha = access
    settings = services.settings.features.get(IdentitySettings)
    username, password_hash = (
        settings.identity_admin_username,
        settings.identity_admin_password_hash,
    )
    credentials = (
        AdminCredentials(username, password_hash)
        if username and password_hash is not None
        else None
    )
    signing = settings.token_keys()[0].secret.get_secret_value().encode()
    admin = AdminAccess(
        credentials,
        hasher,
        AdminSessions(services.valkey, signing),
        (services.rate_limiter, captcha),
    )
    lookup = directory[0]
    users = AdminUsers(services.transactions, directory, services.ai_spend.reports, services.ports)
    states = AccountStates(services.transactions, lookup, markers, services.outbox)

    async def erase(user_id: UUID) -> str:
        return await services.tasks.send(ERASE_ACCOUNT, ScopedTaskPayload(user_id=user_id))

    accounts = AdminAccounts(
        services.transactions,
        lookup,
        hasher,
        directory[1],
        services.outbox,
        services.ports,
    )
    return FeatureParts(
        http_routers=(
            build_admin_session_router(
                admin,
                services.ports,
                (services.rate_limiter, cookies),
                services.settings.calendar.business_time_zone,
            ),
            build_admin_users_router(
                users,
                (states, AdminDeletions(services.transactions, markers, services.outbox, erase)),
                services.ports,
            ),
            build_admin_accounts_router(accounts, passwords, services.ports),
        ),
        agent_tools=admin_people_tools(
            users, states, (services.transactions, ActionItems(services.effects, services.outbox))
        ),
        provides=(
            ADMIN_GATE.bind(admin),
            OPERATOR_AUDIT.bind(OperatorJournal(services.outbox)),
            ACCOUNT_COUNTS.bind(AccountCountsReader(services.transactions)),
        ),
    )
