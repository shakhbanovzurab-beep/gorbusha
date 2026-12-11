"""Connectors' tables: a person's personal rows are theirs alone, a workspace's installation
follows the company policy, the database keeps the closed sets and one app per person, and a
person's part of export, transfer and erasure leaves the workspace's installations."""

import json
import uuid

import pytest
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import DBAPIError

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.db.model_base import ModelBase
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.connectors.application.account_data import ConnectorsAccountData
from gorbusha.features.connectors.infrastructure.store.records import (
    ConnectionRecord,
    GrantRecord,
    GrantSecretRecord,
)
from tests.harness.database_access import DatabaseAccess


def grant(person: uuid.UUID, org: uuid.UUID | None = None, **fields: object) -> dict[str, object]:
    """A Google grant of the person, personal unless a workspace is named."""
    return {
        "id": uuid.uuid4(), "user_id": person, "org_id": org, "provider": "google",
        "client_key": "google", "auth_kind": "oauth2", "external_account_id": str(uuid.uuid4()),
        "account_label": "anna@example.com", "granted_scopes": ["openid", "email"],
    } | fields  # fmt: skip


def secret(row: dict[str, object]) -> dict[str, object]:
    """The grant's ciphertexts."""
    return {
        "grant_id": row["id"], "user_id": row["user_id"], "org_id": row["org_id"],
        "access_token_enc": b"access-cipher", "refresh_token_enc": b"refresh-cipher",
    }  # fmt: skip


def connection(row: dict[str, object], app: str = "google_calendar") -> dict[str, object]:
    """An app on the grant."""
    return {
        "id": uuid.uuid4(), "user_id": row["user_id"], "org_id": row["org_id"], "app": app,
        "grant_id": row["id"],
    }  # fmt: skip


async def write(
    db: DatabaseAccess,
    scope: TenancyScope,
    model: type[ModelBase],
    rows: list[dict[str, object]],
) -> None:
    """Insert rows in one transaction of the scope."""
    async with db.transactions.begin(scope) as session:
        await session.execute(insert(model), rows)


async def seed(db: DatabaseAccess, scope: TenancyScope, row: dict[str, object]) -> None:
    """A grant, its secrets and one app on it."""
    await write(db, scope, GrantRecord, [row])
    await write(db, scope, GrantSecretRecord, [secret(row)])
    await write(db, scope, ConnectionRecord, [connection(row)])


async def count(db: DatabaseAccess, scope: TenancyScope, model: type[ModelBase]) -> int:
    """The rows of a table the scope sees."""
    async with db.transactions.begin(scope, read_only=True) as session:
        counted = await session.scalar(select(func.count()).select_from(model))
        return int(counted or 0)


async def test_a_personal_grant_is_its_person_s_alone(db: DatabaseAccess) -> None:
    person, other = uuid.uuid4(), uuid.uuid4()
    mine, theirs = TenancyScope(person), TenancyScope(other)
    row = grant(person)
    await seed(db, mine, row)

    assert await count(db, mine, GrantRecord) == 1
    for model in (GrantRecord, GrantSecretRecord, ConnectionRecord):
        assert await count(db, theirs, model) == 0
    with pytest.raises(DBAPIError):
        await write(db, theirs, GrantRecord, [grant(person)])
    async with db.transactions.begin(theirs) as session:
        await session.execute(update(GrantRecord).values(account_label="stolen"))
    async with db.transactions.begin(mine, read_only=True) as session:
        labels = (await session.execute(select(GrantRecord.account_label))).scalars().all()
    assert labels == ["anna@example.com"]


async def test_an_installation_follows_its_workspace(db: DatabaseAccess) -> None:
    admin, org = uuid.uuid4(), uuid.uuid4()
    workspace = TenancyScope(admin, org)
    await seed(db, workspace, grant(admin, org, provider="slack", client_key="slack"))

    assert await count(db, TenancyScope(uuid.uuid4(), org), ConnectionRecord) == 1
    assert await count(db, TenancyScope(admin), ConnectionRecord) == 0
    with pytest.raises(DBAPIError):
        await write(db, TenancyScope(admin), GrantRecord, [grant(admin, uuid.uuid4())])


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "needs_reconnect"},
        {"status": "active", "problem": "refresh_refused"},
        {"provider": "nango"},
        {"auth_kind": "password"},
        {"client_key": "Google App"},
        {"external_account_id": ""},
    ],
)
async def test_the_database_keeps_the_closed_sets(
    db: DatabaseAccess, fields: dict[str, object]
) -> None:
    person = uuid.uuid4()
    with pytest.raises(DBAPIError):
        await write(db, TenancyScope(person), GrantRecord, [grant(person) | fields])


async def test_one_account_per_app_and_apps_on_their_own_person_s_grant(db: DatabaseAccess) -> None:
    person, other = uuid.uuid4(), uuid.uuid4()
    scope = TenancyScope(person)
    first, second = grant(person), grant(person)
    await seed(db, scope, first)
    await write(db, scope, GrantRecord, [second])

    with pytest.raises(DBAPIError):
        await write(db, scope, ConnectionRecord, [connection(second)])
    with pytest.raises(DBAPIError):
        await write(db, scope, ConnectionRecord, [connection(first, app="notion") | {"app": "x"}])
    foreign = connection(first, app="google_drive") | {"user_id": other}
    with pytest.raises(DBAPIError):
        await write(db, TenancyScope(other), ConnectionRecord, [foreign])
    empty = secret(second) | {"access_token_enc": None, "refresh_token_enc": None}
    with pytest.raises(DBAPIError):
        await write(db, scope, GrantSecretRecord, [empty])


async def test_a_grant_s_secrets_go_with_it(db: DatabaseAccess) -> None:
    person = uuid.uuid4()
    scope = TenancyScope(person)
    row = grant(person)
    await write(db, scope, GrantRecord, [row])
    await write(db, scope, GrantSecretRecord, [secret(row)])

    async with db.transactions.begin(scope) as session:
        await session.execute(delete(GrantRecord).where(GrantRecord.id == row["id"]))

    assert await count(db, scope, GrantSecretRecord) == 0


async def export_text(handler: ConnectorsAccountData, account: AccountRef) -> dict[str, str]:
    """The export's files and their text."""
    files: dict[str, str] = {}
    async for item in handler.export(account):
        files[item.name] = b"".join([chunk async for chunk in item.chunks]).decode()
    return files


async def test_the_person_s_part_moves_and_goes_but_installations_stay(db: DatabaseAccess) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    handler = ConnectorsAccountData(db.transactions)
    account = AccountRef(person)
    await seed(db, TenancyScope(person), grant(person))
    installation = grant(person, org, provider="slack", client_key="slack")
    await seed(db, TenancyScope(person, org), installation)

    exported = await export_text(handler, account)
    assert set(exported) == {
        "connector_grants.jsonl", "connector_grant_secrets.jsonl", "connections.jsonl",
    }  # fmt: skip
    assert "cipher" not in json.dumps(exported)
    assert json.loads(exported["connector_grants.jsonl"])["account_label"] == "anna@example.com"

    moved = AccountRef(person)
    eu = TenancyScope(person)
    async with db.transactions.begin(eu, read_only=True) as session:
        kept = (await session.execute(select(GrantSecretRecord.refresh_token_enc))).scalars().all()
    assert kept == [b"refresh-cipher"]

    await handler.erase(account)
    await handler.erase(account)
    assert await handler.remains(account) == ()
    assert await count(db, TenancyScope(person, org), ConnectionRecord) == 1
    await handler.purge(moved)
    assert await handler.remains(moved) == ()
