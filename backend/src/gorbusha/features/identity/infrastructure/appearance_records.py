"""A person's Settings > Appearance (one row, absent while they keep the defaults).

Every closed set and range is also a constraint, so the database never holds a look the
cabinet cannot draw. `revision` grows by one with every saved change: the cabinet drops an
answer older than the one it already shows, so two quick changes never undo each other.
"""

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    Text,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase
from gorbusha.features.identity.domain.appearance import (
    CODE_FONT_DEFAULT,
    CODE_FONT_MAX,
    CODE_FONT_MIN,
    INTERFACE_FONT_DEFAULT,
    INTERFACE_FONT_MAX,
    INTERFACE_FONT_MIN,
    Accent,
    DiffMarkers,
    Font,
    Palette,
    ReducedMotion,
    ThemeMode,
)
from gorbusha.features.identity.domain.phone_tabs import (
    ADMIN_TABS,
    PHONE_TABS_MAX,
    PHONE_TABS_MIN,
    STORE_TABS,
    SUPPLIER_TABS,
    AdminSection,
    StoreSection,
    SupplierSection,
)


def listed(values: Iterable[StrEnum]) -> str:
    """The SQL list of a closed set: `'a', 'b'`."""
    return ", ".join(f"'{value.value}'" for value in values)


def bar_check(column: str, sections: Iterable[StrEnum]) -> str:
    """The SQL rule of one bottom bar: known sections only, within the bar's length."""
    known = f"{column} <@ ARRAY[{listed(sections)}]::text[]"
    return f"{known} AND cardinality({column}) BETWEEN {PHONE_TABS_MIN} AND {PHONE_TABS_MAX}"


def bar_default(sections: Iterable[StrEnum]) -> str:
    """The array literal of a bottom bar nobody has changed."""
    return "{" + ",".join(section.value for section in sections) + "}"


# Ограничения таблицы: их же создаёт миграция, тест сверяет модель со схемой.
APPEARANCE_CHECKS: Final[tuple[tuple[str, str], ...]] = (
    (
        "interface_font_size_range",
        f"interface_font_size BETWEEN {INTERFACE_FONT_MIN} AND {INTERFACE_FONT_MAX}",
    ),
    ("code_font_size_range", f"code_font_size BETWEEN {CODE_FONT_MIN} AND {CODE_FONT_MAX}"),
    ("reduced_motion_known", f"reduced_motion IN ({listed(ReducedMotion)})"),
    ("theme_mode_known", f"theme_mode IN ({listed(ThemeMode)})"),
    ("diff_markers_known", f"diff_markers IN ({listed(DiffMarkers)})"),
    ("light_palette_known", f"light_palette IN ({listed(Palette)})"),
    ("dark_palette_known", f"dark_palette IN ({listed(Palette)})"),
    ("light_accent_known", f"light_accent IN ({listed(Accent)})"),
    ("dark_accent_known", f"dark_accent IN ({listed(Accent)})"),
    ("light_font_known", f"light_font IN ({listed(Font)})"),
    ("dark_font_known", f"dark_font IN ({listed(Font)})"),
    ("supplier_phone_tabs_known", bar_check("supplier_phone_tabs", SupplierSection)),
    ("store_phone_tabs_known", bar_check("store_phone_tabs", StoreSection)),
    ("admin_phone_tabs_known", bar_check("admin_phone_tabs", AdminSection)),
    ("revision_positive", "revision > 0"),
)


class UserAppearance(ModelBase):
    """Settings > Appearance of one person."""

    __tablename__ = "user_appearance"
    __table_args__ = tuple(CheckConstraint(sql, name=name) for name, sql in APPEARANCE_CHECKS)

    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    interface_font_size: Mapped[int] = mapped_column(
        SmallInteger, server_default=str(INTERFACE_FONT_DEFAULT)
    )
    code_font_size: Mapped[int] = mapped_column(SmallInteger, server_default=str(CODE_FONT_DEFAULT))
    reduced_motion: Mapped[str] = mapped_column(Text, server_default=ReducedMotion.SYSTEM.value)
    theme_mode: Mapped[str] = mapped_column(Text, server_default=ThemeMode.LIGHT.value)
    separate_themes: Mapped[bool] = mapped_column(Boolean, server_default=false())
    light_palette: Mapped[str] = mapped_column(Text, server_default=Palette.DEFAULT.value)
    light_accent: Mapped[str] = mapped_column(Text, server_default=Accent.PALETTE.value)
    light_font: Mapped[str] = mapped_column(Text, server_default=Font.GEIST.value)
    dark_palette: Mapped[str] = mapped_column(Text, server_default=Palette.DEFAULT.value)
    dark_accent: Mapped[str] = mapped_column(Text, server_default=Accent.PALETTE.value)
    dark_font: Mapped[str] = mapped_column(Text, server_default=Font.GEIST.value)
    streamer_mode: Mapped[bool] = mapped_column(Boolean, server_default=false())
    diff_markers: Mapped[str] = mapped_column(Text, server_default=DiffMarkers.COLOR.value)
    supplier_phone_tabs: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=bar_default(SUPPLIER_TABS)
    )
    store_phone_tabs: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=bar_default(STORE_TABS)
    )
    admin_phone_tabs: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=bar_default(ADMIN_TABS)
    )
    revision: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


APPEARANCE_MODELS: Final = (UserAppearance,)
