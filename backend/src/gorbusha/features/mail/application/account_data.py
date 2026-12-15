"""A person's drafts in account mailboxes, for export and erasure (ADR 0045 point 7, ADR 0100).

The mailbox, its messages, labels and Leo's readings belong to the account, not to a person,
and stay with it. A draft is the person's own unsent text: export gives it as JSON Lines,
erasure deletes the drafts with their files in the bucket. A repeat changes nothing.
"""

from collections.abc import AsyncIterator
from typing import Final, cast
from uuid import UUID

from sqlalchemy import Table, delete, exists, select

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PersonRows, person_lines
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.mail.infrastructure.client_records import Draft, DraftAttachment

OWNER: Final = "mail"
MAIL_ACCOUNT_DATA: Final = AccountDataSpec(OWNER, (TableCoverage("mail_drafts", Treatment.ERASE),))
DRAFTS: Final = PersonRows(
    cast("Table", Draft.__table__),
    (
        "id",
        "org_id",
        "mode",
        "to_addresses",
        "cc_addresses",
        "bcc_addresses",
        "subject",
        "text",
        "created_at",
        "updated_at",
    ),
    key="id",
)


class MailAccountData:
    """The `core.account_data_handlers` binding of mail."""

    def __init__(self, transactions: Transactions, objects: ObjectStorage) -> None:
        self._transactions = transactions
        self._objects = objects

    @property
    def owner(self) -> str:
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """The person's drafts as one JSON Lines file."""
        scope = TenancyScope(account.user_id)
        yield ExportFile(
            "mail_drafts.jsonl", person_lines(self._transactions, scope, DRAFTS, account.user_id)
        )

    async def erase(self, account: AccountRef) -> None:
        """Delete the person's drafts in every account and their files in the bucket."""
        async with self._transactions.begin(
            TenancyScope(account.user_id), read_only=True
        ) as session:
            drafts = list(
                (
                    await session.execute(
                        select(Draft.id, Draft.org_id).where(Draft.user_id == account.user_id)
                    )
                ).all()
            )
            keys = list(
                await session.scalars(
                    select(DraftAttachment.object_key).where(
                        DraftAttachment.draft_id.in_([draft_id for draft_id, _ in drafts])
                    )
                )
            )
        orgs: set[UUID] = {org_id for _, org_id in drafts}
        for org_id in orgs:
            async with self._transactions.begin(TenancyScope(account.user_id, org_id)) as session:
                await session.execute(
                    delete(Draft).where(Draft.user_id == account.user_id, Draft.org_id == org_id)
                )
        if keys:
            await self._objects.delete_many(keys)

    async def purge(self, account: AccountRef) -> None:
        del account

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """The tables still holding a row of the person."""
        async with self._transactions.begin(
            TenancyScope(account.user_id), read_only=True
        ) as session:
            held = await session.scalar(select(exists().where(Draft.user_id == account.user_id)))
        return ("mail_drafts",) if held else ()
