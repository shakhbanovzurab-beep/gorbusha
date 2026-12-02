"""Creating, updating, revoking and authenticating keys (G5.1)."""

import uuid
from datetime import UTC, datetime
from typing import cast

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.authentication import ApiKeyAuthenticator
from gorbusha.features.api_access.application.keys import ApiKeys, KeyDraft, KeyPatch
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import (
    ApiEnvironment,
    ApiScope,
    issue_secret,
)
from gorbusha.features.api_access.infrastructure.records import ApiKeyRecord
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
    PublicAccountReader,
    Viewer,
)
from tests.harness.connections import fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

NOW = datetime(2026, 11, 23, 12, tzinfo=UTC)


class Accounts:
    def __init__(self) -> None:
        self.known: dict[uuid.UUID, PublicAccount] = {}

    def add(self, kind: AccountKind) -> uuid.UUID:
        org = uuid.uuid4()
        self.known[org] = PublicAccount(org, kind, AccountStatus.ACTIVE, "Компания", "")
        return org

    async def public_account(self, session: object, org_id: uuid.UUID) -> PublicAccount | None:
        del session
        return self.known.get(org_id)


def access(org: uuid.UUID, user: uuid.UUID, kind: AccountKind) -> ApiAccess:
    return ApiAccess(
        Home.RU,
        org,
        user,
        kind,
        Viewer(user_id=user, account_id=org),
    )


def services(homes: DatabaseAccess) -> tuple[ApiKeys, Accounts, PortDirectory]:
    accounts = Accounts()
    ports = PortDirectory()
    ports.install([PUBLIC_ACCOUNT_READER.bind(cast("PublicAccountReader", accounts))])
    return ApiKeys(homes.transactions, clock=lambda: NOW), accounts, ports


async def test_the_api_access_tables_exist_in_both_homes(run_slot: RunSlot) -> None:
    for home in Home:
        for table in (
            "api_keys",
            "api_request_logs",
            "webhook_endpoints",
            "webhook_deliveries",
            "telegram_connections",
        ):
            assert await fetch_value(
                run_slot.claimed.connections[home],
                "SELECT to_regclass(%s) IS NOT NULL",
                (f"public.{table}",),
            )


async def test_a_test_key_is_refused_until_a_sandbox_exists(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    keys, accounts, ports = services(homes)
    org = accounts.add(AccountKind.SUPPLIER)
    user = uuid.uuid4()
    actor = access(org, user, AccountKind.SUPPLIER)

    with pytest.raises(AppError) as created:
        await keys.create(
            actor,
            KeyDraft("Тест", [ApiScope.CATALOG_READ], ApiEnvironment.TEST),
        )

    issued = issue_secret(ApiEnvironment.TEST, "supplier")
    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=org)) as session:
        session.add(
            ApiKeyRecord(
                id=uuid.uuid4(),
                account_id=org,
                name="Старый тест",
                prefix=issued.prefix,
                secret_hash=issued.digest,
                environment=ApiEnvironment.TEST.value,
                scopes=[ApiScope.CATALOG_READ.value],
                created_by=user,
            )
        )
    authenticator = ApiKeyAuthenticator(homes.transactions, ports, clock=lambda: NOW)
    with pytest.raises(AppError) as refused:
        await authenticator.authenticate(f"Bearer {issued.secret}")

    assert created.value.code == "test_environment_unavailable"
    assert refused.value.code == "test_environment_unavailable"
    assert issued.secret.startswith("sk_test_sup_")


async def test_a_key_is_shown_once_and_only_its_digest_is_stored(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    keys, accounts, _ = services(homes)
    org = accounts.add(AccountKind.SUPPLIER)
    user = uuid.uuid4()
    created = await keys.create(
        access(org, user, AccountKind.SUPPLIER),
        KeyDraft("ERP", [ApiScope.CATALOG_READ, ApiScope.PRICES_WRITE], ApiEnvironment.LIVE, 30),
    )

    [stored] = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT secret_hash, prefix, scopes FROM api_keys WHERE id = %s",
        (created.id,),
    )

    assert created.secret is not None
    assert created.secret.startswith("sk_live_sup_")
    assert stored["secret_hash"] != created.secret
    assert stored["prefix"] == created.secret[:24]
    assert set(stored["scopes"]) == {"catalog:read", "prices:write"}
    assert (await keys.all(access(org, user, AccountKind.SUPPLIER)))[0].secret is None


async def test_a_foreign_account_does_not_see_or_revoke_the_key(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    keys, accounts, _ = services(homes)
    org = accounts.add(AccountKind.SUPPLIER)
    other = accounts.add(AccountKind.SUPPLIER)
    user = uuid.uuid4()
    created = await keys.create(
        access(org, user, AccountKind.SUPPLIER), KeyDraft("ERP", [ApiScope.CATALOG_READ])
    )

    assert await keys.all(access(other, user, AccountKind.SUPPLIER)) == ()
    with pytest.raises(AppError) as refused:
        await keys.revoke(access(other, user, AccountKind.SUPPLIER), created.id)
    assert refused.value.code == "api_key_not_found"


async def test_update_revoke_and_delete(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    keys, accounts, _ = services(homes)
    org = accounts.add(AccountKind.SUPPLIER)
    user = uuid.uuid4()
    actor = access(org, user, AccountKind.SUPPLIER)
    created = await keys.create(actor, KeyDraft("ERP", [ApiScope.CATALOG_READ]))

    updated = await keys.update(
        actor,
        created.id,
        KeyPatch(name="Склад", rate_limit_per_minute=600, expires_in_days=None, set_expiry=True),
    )
    revoked = await keys.revoke(actor, created.id)
    with pytest.raises(AppError) as inactive:
        await keys.update(actor, created.id, KeyPatch(name="Ещё"))
    await keys.delete(actor, created.id)

    assert (updated.name, updated.rate_limit_per_minute) == ("Склад", 600)
    assert revoked.status == "revoked"
    assert inactive.value.code == "api_key_not_active"
    assert await keys.all(actor) == ()


async def test_a_real_secret_authenticates_and_a_revoked_one_does_not(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    keys, accounts, ports = services(homes)
    org = accounts.add(AccountKind.SUPPLIER)
    user = uuid.uuid4()
    actor = access(org, user, AccountKind.SUPPLIER)
    created = await keys.create(
        actor, KeyDraft("ERP", [ApiScope.CATALOG_READ, ApiScope.STOCK_READ])
    )
    authenticator = ApiKeyAuthenticator(homes.transactions, ports, clock=lambda: NOW)

    assert created.secret is not None
    principal = await authenticator.authenticate(f"Bearer {created.secret}")
    await keys.revoke(actor, created.id)
    with pytest.raises(AppError) as refused:
        await authenticator.authenticate(f"Bearer {created.secret}")
    with pytest.raises(AppError) as unknown:
        await authenticator.authenticate("Bearer sk_live_sup_wrong")

    assert principal.account_id == org
    assert principal.kind is AccountKind.SUPPLIER
    assert principal.scopes == {"catalog:read", "stock:read"}
    assert refused.value.code == "revoked_api_key"
    assert unknown.value.code == "invalid_api_key"
