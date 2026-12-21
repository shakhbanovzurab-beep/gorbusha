"""Settings > Appearance on the server (ADR 0109, 2026-12-21).

One row per person who changed something: the interface and code font sizes, motion, the
theme with a look per theme, streamer mode and the diff markers, each closed set and range a
constraint. The table is personal: row-level security admits only the person's own row.
Rolling back drops it; the cabinet then keeps the look it cached in the browser.
"""

import sqlalchemy as sa
from alembic import op

from gorbusha.core.db.migration_scope import (
    APPLICATION_WRITES,
    MigrationScope,
    disable_user_isolation,
    enable_user_isolation,
    grant_to_application,
    revoke_from_application,
)

revision: str = "c4e8a2f6d1b9"
down_revision: str | None = "a7c9e1f3b5d7"
branch_labels: str | None = None
depends_on: str | None = None

TABLE = "user_appearance"
MOTION = "'system', 'on', 'off'"
MODES = "'light', 'dark', 'system'"
MARKERS = "'color', 'signs'"
PALETTES = "'default', 'brutalist', 'soft-pop', 'tangerine'"
ACCENTS = "'palette', 'blue', 'violet', 'green', 'orange', 'rose'"
FONTS = (
    "'geist', 'inter', 'notoSans', 'nunitoSans', 'figtree', 'roboto', 'raleway', 'dmSans', "
    "'publicSans', 'outfit', 'geistMono', 'geistPixelSquare', 'jetBrainsMono', 'notoSerif', "
    "'robotoSlab', 'merriweather', 'lora', 'playfairDisplay'"
)
# Ограничения на момент ревизии; модель держит те же, тест сверяет её со схемой.
CHECKS = (
    ("interface_font_size_range", "interface_font_size BETWEEN 12 AND 20"),
    ("code_font_size_range", "code_font_size BETWEEN 10 AND 20"),
    ("reduced_motion_known", f"reduced_motion IN ({MOTION})"),
    ("theme_mode_known", f"theme_mode IN ({MODES})"),
    ("diff_markers_known", f"diff_markers IN ({MARKERS})"),
    ("light_palette_known", f"light_palette IN ({PALETTES})"),
    ("dark_palette_known", f"dark_palette IN ({PALETTES})"),
    ("light_accent_known", f"light_accent IN ({ACCENTS})"),
    ("dark_accent_known", f"dark_accent IN ({ACCENTS})"),
    ("light_font_known", f"light_font IN ({FONTS})"),
    ("dark_font_known", f"dark_font IN ({FONTS})"),
    ("revision_positive", "revision > 0"),
)


def text_column(name: str, default: str) -> sa.Column[str]:
    return sa.Column(name, sa.Text(), server_default=default, nullable=False)


def upgrade(scope: MigrationScope) -> None:
    """Create the table, its constraints, the person's isolation and the grant."""
    op.create_table(
        TABLE,
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("interface_font_size", sa.SmallInteger(), server_default="14", nullable=False),
        sa.Column("code_font_size", sa.SmallInteger(), server_default="12", nullable=False),
        text_column("reduced_motion", "system"),
        text_column("theme_mode", "light"),
        sa.Column("separate_themes", sa.Boolean(), server_default=sa.false(), nullable=False),
        text_column("light_palette", "default"),
        text_column("light_accent", "palette"),
        text_column("light_font", "geist"),
        text_column("dark_palette", "default"),
        text_column("dark_accent", "palette"),
        text_column("dark_font", "geist"),
        sa.Column("streamer_mode", sa.Boolean(), server_default=sa.false(), nullable=False),
        text_column("diff_markers", "color"),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f(f"fk_{TABLE}_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f(f"pk_{TABLE}")),
        *(sa.CheckConstraint(sql, name=op.f(f"ck_{TABLE}_{name}")) for name, sql in CHECKS),
    )
    enable_user_isolation(TABLE)
    grant_to_application(scope, TABLE, APPLICATION_WRITES)


def downgrade(scope: MigrationScope) -> None:
    """Drop the grant, the isolation and the table."""
    revoke_from_application(scope, TABLE)
    disable_user_isolation(TABLE)
    op.drop_table(TABLE)
