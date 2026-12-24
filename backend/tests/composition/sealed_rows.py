"""One row in every table with sealed columns, written past row-level security.

`ROWS` names what each table needs besides its ciphertexts. A slice that seals a column in a
new table adds its row here: the test of the key pass fails until it does.
"""

import uuid
from collections.abc import Callable, Mapping
from typing import Final

from psycopg import sql
from psycopg.types.json import Jsonb

from gorbusha.core.crypto.sealed_columns import SealedTable
from tests.harness.connections import Connection

type Row = dict[str, object]
PERSON: Final = uuid.uuid4()
COMPANY: Final = uuid.uuid4()
OTHER: Final = uuid.uuid4()
CONVERSATION: Final = uuid.uuid4()
GRANT: Final = uuid.uuid4()

# Строки, на которые ссылаются таблицы с секретами.
PARENTS: Final[Mapping[str, Row]] = {
    "organizations": {
        "id": COMPANY, "slug": "sealed", "name": "Техномир", "created_by": PERSON,
    },
    "memberships": {
        "id": uuid.uuid4(), "org_id": COMPANY, "user_id": PERSON, "role": "owner",
    },
    "connector_grants": {
        "id": GRANT, "user_id": PERSON, "org_id": COMPANY, "provider": "slack",
        "client_key": "slack", "auth_kind": "oauth2", "external_account_id": "team-1",
    },
}  # fmt: skip
ROWS: Final[Mapping[str, Row]] = {
    "ai_provider_keys": {"provider": "openrouter"},
    "email_messages": {
        "id": uuid.uuid4(), "recipient": "a@example.com", "locale": "ru", "kind": "account",
        "template": "probe", "params": Jsonb({}), "message_id": "<probe@example.com>",
    },
    "push_subscriptions": {
        "id": uuid.uuid4(), "user_id": PERSON, "endpoint_hash": "0" * 64,
        "endpoint_host": "push.example.com",
    },
    "telegram_connections": {"account_id": COMPANY},
    "webhook_endpoints": {
        "id": uuid.uuid4(), "account_id": COMPANY, "url": "https://example.com/hook",
        "secret_prefix": "whsec_",
    },
    "connector_grant_secrets": {"grant_id": GRANT, "user_id": PERSON, "org_id": COMPANY},
    "mailboxes": {
        "id": uuid.uuid4(), "org_id": COMPANY, "created_by": PERSON,
        "address": "shop@example.com", "local_part": "shop", "imap_host": "imap.example.com",
        "imap_port": 993, "smtp_host": "smtp.example.com", "smtp_port": 465,
    },
    "conversations": {
        "id": CONVERSATION, "store_org_id": COMPANY, "supplier_org_id": OTHER,
        "store_name": "Магазин", "supplier_name": "Поставщик",
    },
    "messages": {
        "id": uuid.uuid4(), "conversation_id": CONVERSATION, "store_org_id": COMPANY,
        "supplier_org_id": OTHER, "sender_org_id": OTHER, "sender_user_id": PERSON,
        "seq": 1, "client_id": "c-1", "kind": "text",
    },
}  # fmt: skip


async def insert(connection: Connection, table: str, row: Row) -> None:
    """Insert one row over the owner's connection."""
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, row)),
        sql.SQL(", ").join(sql.Placeholder() * len(row)),
    )
    await connection.execute(query, tuple(row.values()))


async def seed(
    connection: Connection, tables: tuple[SealedTable, ...], seal: Callable[[str], bytes]
) -> None:
    """A row in every sealed table; each sealed column holds its own name, sealed."""
    # Одна транзакция: у компании к её концу обязан быть владелец.
    async with connection.transaction():
        for name, row in PARENTS.items():
            await insert(connection, name, row)
    for table in tables:
        sealed = {column.name: seal(f"{table.name}.{column.name}") for column in table.columns}
        await insert(connection, table.name, {**ROWS[table.name], **sealed})


async def stored(connection: Connection, tables: tuple[SealedTable, ...]) -> dict[str, bytes]:
    """The ciphertext of every sealed column of the seeded rows, by `table.column`."""
    found = {}
    for table in tables:
        query = sql.SQL("SELECT * FROM {}").format(sql.Identifier(table.name))
        [row] = await (await connection.execute(query)).fetchall()
        for column in table.columns:
            found[f"{table.name}.{column.name}"] = bytes(row[column.name])
    return found
