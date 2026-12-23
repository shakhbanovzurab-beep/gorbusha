"""The account's mail contacts: everyone it has written with (ADR 0100).

A contact is an address the account received mail from (spam, drafts and trash aside) or
sent mail to, with the name it last went by, how many messages it took part in and when
the last one was. The account's own address is not a contact. Read from the stored
mailbox in one aggregate, so the panel opens without touching IMAP.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from sqlalchemy import select, text

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.infrastructure.records import Mailbox

CONTACTS_MAX: Final = 500

PEOPLE: Final = """
WITH people AS (
    SELECT lower(m.from_address) AS address, m.from_name AS name, m.sent_at AS at
    FROM mail_messages m JOIN mail_folders f ON f.id = m.folder_id
    WHERE m.org_id = :org_id AND NOT m.deleted
      AND f.role NOT IN ('sent', 'drafts', 'spam', 'trash')
    UNION ALL
    SELECT lower(r ->> 'address'), coalesce(r ->> 'name', ''), m.sent_at
    FROM mail_messages m JOIN mail_folders f ON f.id = m.folder_id,
         jsonb_array_elements(m.to_addresses || m.cc_addresses) AS r
    WHERE m.org_id = :org_id AND NOT m.deleted AND f.role = 'sent'
)
SELECT * FROM (
SELECT address,
       (array_agg(name ORDER BY (name <> '') DESC, at DESC))[1] AS name,
       count(*) AS messages,
       max(at) AS last_at
FROM people
WHERE address <> '' AND address <> :own
  AND (:pattern = '' OR address ILIKE :pattern ESCAPE '\\' OR name ILIKE :pattern ESCAPE '\\')
GROUP BY address
) AS contacts
"""


class ContactOrder(StrEnum):
    """How the contacts are sorted."""

    RECENT = "recent"
    NAME = "name"


# Оба запроса собраны заранее: порядок выбирается из перечисления, а не подставляется в SQL.
STATEMENTS: Final = {
    # nosemgrep: avoid-sqlalchemy-text — обе строки постоянные, значения идут параметрами
    ContactOrder.RECENT: text(PEOPLE + "ORDER BY last_at DESC, address LIMIT :limit"),
    # nosemgrep: avoid-sqlalchemy-text — то же: порядок задан константой
    ContactOrder.NAME: text(
        PEOPLE + "ORDER BY lower(coalesce(nullif(name, ''), address)), address LIMIT :limit"
    ),
}


@dataclass(frozen=True, slots=True)
class ContactFacts:
    """One person the account has written with."""

    address: str
    name: str
    messages: int
    last_at: datetime


class MailContacts:
    """Reads the account's contacts from its stored mail."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def contacts(
        self, org_id: UUID, query: str, order: ContactOrder
    ) -> tuple[ContactFacts, ...]:
        """Up to 500 contacts whose address or name contains the query, in the order asked."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            own = await session.scalar(select(Mailbox.address).where(Mailbox.org_id == org_id))
            rows = await session.execute(
                STATEMENTS[order],
                {
                    "org_id": org_id,
                    "own": (own or "").lower(),
                    "pattern": _pattern(query),
                    "limit": CONTACTS_MAX,
                },
            )
            return tuple(
                ContactFacts(row.address, row.name or "", int(row.messages), row.last_at)
                for row in rows
            )


def _pattern(query: str) -> str:
    """An ILIKE pattern for a substring, its own % and _ taken literally."""
    cleaned = query.strip()
    if not cleaned:
        return ""
    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
