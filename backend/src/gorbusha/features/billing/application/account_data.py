"""Billing's handler of a person's data: subscriptions, usage, packs and sales inquiries.

Export gives every table (a device claim without its hash), erasure deletes them (ADR 0007:
tombstones go with their account). Payments, kept by law, arrive with their step.
"""

from collections.abc import AsyncIterator
from typing import Final

from sqlalchemy import delete

from gorbusha.core.account_data.handlers import AccountRef, ExportFile
from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment
from gorbusha.core.db.person_rows import PersonRows, person_lines, tables_holding, whole_rows
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.billing.infrastructure.minutes_records import (
    FreePlanDeviceRecord,
    UsageEventRecord,
)
from gorbusha.features.billing.infrastructure.payment_records import PaymentRecord
from gorbusha.features.billing.infrastructure.sales_records import SalesInquiryRecord
from gorbusha.features.billing.infrastructure.subscription_records import (
    SubscriptionRecord,
    SubscriptionSegmentRecord,
)
from gorbusha.features.billing.infrastructure.token_records import (
    CreditLedgerRecord,
    TokenUsageRecord,
)

OWNER: Final = "billing"
# Модели в порядке стирания; ключ страницы выгрузки у заявки устройства — её хэш.
MODELS: Final = (
    SubscriptionSegmentRecord,
    SubscriptionRecord,
    UsageEventRecord,
    FreePlanDeviceRecord,
    TokenUsageRecord,
    CreditLedgerRecord,
    SalesInquiryRecord,
)
ACCOUNT_DATA: Final = AccountDataSpec(
    OWNER,
    (
        *(TableCoverage(model.__tablename__, Treatment.ERASE) for model in MODELS),
        # Платёжные строки остаются по закону (402-ФЗ), человек обезличивается.
        TableCoverage("payment_transactions", Treatment.KEEP_BY_LAW),
    ),
)
TABLES: Final = tuple(model.metadata.tables[model.__tablename__] for model in MODELS)
DEVICES: Final = FreePlanDeviceRecord.__tablename__
ROWS: Final = tuple(
    whole_rows(table, key="device_hash" if table.name == DEVICES else "id") for table in TABLES
)
EXPORTED: Final = tuple(
    PersonRows(rows.table, ("claimed_at",), key="device_hash") if rows.table.name == DEVICES
    else rows
    for rows in ROWS
)  # fmt: skip
# Платёжные строки читаются в скоупе плательщика, целыми строками.
PAYMENTS: Final = whole_rows(PaymentRecord.metadata.tables[PaymentRecord.__tablename__], key="id")


class BillingAccountData:
    """The `core.account_data_handlers` binding of billing."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    @property
    def owner(self) -> str:
        """Billing's declaration."""
        return OWNER

    async def export(self, account: AccountRef) -> AsyncIterator[ExportFile]:
        """One JSON Lines file per table; payments come from the acquirer's table."""
        scope = TenancyScope(account.user_id)
        for rows in EXPORTED:
            lines = person_lines(self._transactions, scope, rows, account.user_id)
            yield ExportFile(f"{rows.table.name}.jsonl", lines)
        paid_in = TenancyScope(account.user_id)
        yield ExportFile(
            f"{PAYMENTS.table.name}.jsonl",
            person_lines(self._transactions, paid_in, PAYMENTS, account.user_id),
        )

    async def erase(self, account: AccountRef) -> None:
        """Delete the subscription and its queue in the database."""
        await self.purge(account)

    async def purge(self, account: AccountRef) -> None:
        """Delete both tables' rows in the database."""
        scope = TenancyScope(account.user_id)
        async with self._transactions.begin(scope) as session:
            for model in MODELS:
                await session.execute(delete(model).where(model.user_id == account.user_id))

    async def remains(self, account: AccountRef) -> tuple[str, ...]:
        """The tables that still hold the person's rows."""
        scope = TenancyScope(account.user_id)
        return await tables_holding(self._transactions, scope, list(TABLES), account.user_id)
