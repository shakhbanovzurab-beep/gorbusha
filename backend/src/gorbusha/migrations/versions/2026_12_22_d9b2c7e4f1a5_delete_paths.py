"""Indexes for mass deletes; indexes another one already covers go (platform audit, 2026-12-22).

PostgreSQL looks for the rows that reference a deleted one. Four such references had no index, so
every deleted row cost a pass over the referencing table: erasing an account with 1 000 messages
among 200 000 took 45 seconds, and one with more could never finish within the statement limit.
With the index it takes 30 milliseconds.

The dropped indexes are the exact leading columns of another index of the same table, usually of
its unique constraint: no plan loses anything, and every insert and update writes one less.

Both parts only change access paths: the running release reads and writes as before.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import MigrationScope

revision: str = "d9b2c7e4f1a5"
down_revision: str | None = "c4e8f1a6b2d9"
branch_labels: str | None = None
depends_on: str | None = None

# Индекс, таблица, ссылка; частичный — там, где ссылка чаще пуста.
REFERENCES = (
    ("ix_messages_reply_to", "messages", "reply_to_id", True),
    ("ix_mail_attachments_message", "mail_attachments", "message_id", False),
    ("ix_mail_drafts_source_message", "mail_drafts", "source_message_id", True),
    ("ix_agent_actions_thread", "agent_actions", "thread_id", True),
)
# Индекс, таблица, столбцы; справа — индекс, который его покрывает.
COVERED = (
    ("ix_messages_conversation_seq", "messages", ["conversation_id", "seq"]),  # uq_…_seq
    ("ix_message_reactions_message", "message_reactions", ["message_id"]),  # pk
    ("ix_market_listings_org", "market_listings", ["org_id"]),  # uq_…_org_product
    ("ix_market_listings_sale", "market_listings", ["sale_price"]),  # ix_…_sale_id
    ("ix_vendors_org", "vendors", ["org_id"]),  # uq_vendors_org_normalized
    ("ix_catalog_views_org_user", "catalog_views", ["org_id", "user_id"]),  # uq_…_user_name
    ("ix_order_draft_items_draft", "order_draft_items", ["draft_id"]),  # uq_…_line
    ("ix_shop_cart_items_cart", "shop_cart_items", ["cart_id"]),  # uq_shop_cart_items_ref
    ("ix_calendar_reminders_event", "calendar_reminders", ["event_id"]),  # pk
    (
        "ix_store_product_categories_org_name",
        "store_product_categories",
        ["org_id", "name"],
    ),  # uq_store_product_categories_org_name
    (
        "ix_provider_prices_lookup",
        "provider_prices",
        ["provider", "model", "unit", "effective_from"],
    ),  # uq_provider_prices_provider
)


def upgrade(scope: MigrationScope) -> None:
    """Index the references of mass deletes and drop the covered indexes."""
    del scope
    for name, table, column, partial in REFERENCES:
        # Имя колонки — из списка выше, не из данных.
        where = sa.text(f"{column} IS NOT NULL") if partial else None  # nosemgrep
        op.create_index(name, table, [column], postgresql_where=where)
    for name, table, _ in COVERED:
        op.drop_index(name, table_name=table)


def downgrade(scope: MigrationScope) -> None:
    """The indexes of the previous revision."""
    del scope
    for name, table, columns in reversed(COVERED):
        op.create_index(name, table, columns)
    for name, table, _, _ in reversed(REFERENCES):
        op.drop_index(name, table_name=table)
