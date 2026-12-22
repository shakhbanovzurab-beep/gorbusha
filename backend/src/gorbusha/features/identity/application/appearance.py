"""Settings > Appearance: read whole, changed field by field, restored to the defaults.

Nothing is stored until the person changes something; a missing row reads as the defaults at
revision 0. A change locks the row, applies the named fields and saves them with the next
revision; a change that keeps every value writes nothing and answers the stored revision,
so a repeated request is harmless. Restoring the defaults is a change like any other: the
revision keeps growing, so a tab holding an older answer never brings the old look back.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.identity.domain.appearance import (
    Accent,
    Appearance,
    AppearanceChanges,
    AppearanceRuleError,
    DiffMarkers,
    Font,
    Palette,
    ReducedMotion,
    ThemeLook,
    ThemeMode,
    changed,
)
from gorbusha.features.identity.domain.phone_tabs import (
    AdminSection,
    PhoneTabs,
    StoreSection,
    SupplierSection,
)
from gorbusha.features.identity.infrastructure.appearance_records import UserAppearance


@dataclass(frozen=True, slots=True)
class StoredAppearance:
    """The settings with the revision they were saved at; revision 0 means never saved."""

    appearance: Appearance
    revision: int
    updated_at: datetime | None


DEFAULTS = StoredAppearance(Appearance(), 0, None)


def stored_of(record: UserAppearance | None) -> StoredAppearance:
    """The row as settings, or the defaults when the person never changed any."""
    if record is None:
        return DEFAULTS
    appearance = Appearance(
        interface_font_size=record.interface_font_size,
        code_font_size=record.code_font_size,
        reduced_motion=ReducedMotion(record.reduced_motion),
        theme_mode=ThemeMode(record.theme_mode),
        separate_themes=record.separate_themes,
        light=ThemeLook(
            Palette(record.light_palette), Accent(record.light_accent), Font(record.light_font)
        ),
        dark=ThemeLook(
            Palette(record.dark_palette), Accent(record.dark_accent), Font(record.dark_font)
        ),
        streamer_mode=record.streamer_mode,
        diff_markers=DiffMarkers(record.diff_markers),
        phone_tabs=PhoneTabs(
            supplier=tuple(SupplierSection(name) for name in record.supplier_phone_tabs),
            store=tuple(StoreSection(name) for name in record.store_phone_tabs),
            admin=tuple(AdminSection(name) for name in record.admin_phone_tabs),
        ),
    )
    return StoredAppearance(appearance, record.revision, record.updated_at)


def columns_of(appearance: Appearance) -> dict[str, Any]:
    """The row's columns of the settings."""
    return {
        "interface_font_size": appearance.interface_font_size,
        "code_font_size": appearance.code_font_size,
        "reduced_motion": appearance.reduced_motion.value,
        "theme_mode": appearance.theme_mode.value,
        "separate_themes": appearance.separate_themes,
        "light_palette": appearance.light.palette.value,
        "light_accent": appearance.light.accent.value,
        "light_font": appearance.light.font.value,
        "dark_palette": appearance.dark.palette.value,
        "dark_accent": appearance.dark.accent.value,
        "dark_font": appearance.dark.font.value,
        "streamer_mode": appearance.streamer_mode,
        "diff_markers": appearance.diff_markers.value,
        "supplier_phone_tabs": [section.value for section in appearance.phone_tabs.supplier],
        "store_phone_tabs": [section.value for section in appearance.phone_tabs.store],
        "admin_phone_tabs": [section.value for section in appearance.phone_tabs.admin],
    }


class Appearances:
    """Reads and writes a person's Settings > Appearance."""

    def __init__(
        self, transactions: Transactions, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._transactions = transactions
        self._clock = clock

    async def read(self, principal: Principal) -> StoredAppearance:
        """The person's settings."""
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            return stored_of(await session.get(UserAppearance, principal.user_id))

    async def change(self, principal: Principal, changes: AppearanceChanges) -> StoredAppearance:
        """Apply the named fields; refused as a whole when one breaks its rule."""
        async with self._transactions.begin(principal.scope()) as session:
            current = await _locked(session, principal)
            try:
                wanted = changed(current.appearance, changes)
            except AppearanceRuleError as error:
                raise AppError(error.code, HTTPStatus.UNPROCESSABLE_CONTENT) from error
            return await self._save(session, principal, current, wanted)

    async def restore_defaults(self, principal: Principal) -> StoredAppearance:
        """Every field back to its default, at the next revision."""
        async with self._transactions.begin(principal.scope()) as session:
            current = await _locked(session, principal)
            return await self._save(session, principal, current, Appearance())

    async def _save(
        self,
        session: AsyncSession,
        principal: Principal,
        current: StoredAppearance,
        wanted: Appearance,
    ) -> StoredAppearance:
        if wanted == current.appearance and current.revision > 0:
            return current
        now = self._clock()
        values = columns_of(wanted) | {"updated_at": now}
        # Первую строку человека могут вставить два запроса сразу: ревизия всё равно растёт.
        revision = await session.scalar(
            insert(UserAppearance)
            .values(user_id=principal.user_id, revision=current.revision + 1, **values)
            .on_conflict_do_update(
                index_elements=[UserAppearance.user_id],
                set_=values | {"revision": UserAppearance.revision + 1},
            )
            .returning(UserAppearance.revision)
        )
        if revision is None:
            message = "сохранение внешнего вида не вернуло ревизию"
            raise RuntimeError(message)
        return StoredAppearance(wanted, revision, now)


async def _locked(session: AsyncSession, principal: Principal) -> StoredAppearance:
    record = await session.get(UserAppearance, principal.user_id, with_for_update=True)
    return stored_of(record)
