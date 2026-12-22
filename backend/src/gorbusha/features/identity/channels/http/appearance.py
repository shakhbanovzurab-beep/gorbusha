"""Settings > Appearance: `GET`, `PATCH` and `DELETE /v1/me/appearance` (class web).

The same settings serve both panels, every browser and every device of the person. `PATCH`
takes any subset of the fields — a theme's look may name only some of its own, the phone's
bottom bar only some of the panels — and answers
the whole settings as saved with their `revision`; `DELETE` restores the defaults at the next
revision. The cabinet keeps the answer with the highest revision it has seen. A value outside
a closed set, a size outside its range or a repeated section is a 422 and changes nothing.
"""

from datetime import datetime, timedelta
from typing import Annotated, Final, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.identity.application.appearance import Appearances, StoredAppearance
from gorbusha.features.identity.contracts import Principal, bearer_principal
from gorbusha.features.identity.domain.appearance import (
    CODE_FONT_MAX,
    CODE_FONT_MIN,
    INTERFACE_FONT_MAX,
    INTERFACE_FONT_MIN,
    Accent,
    AppearanceChanges,
    DiffMarkers,
    Font,
    LookChanges,
    Palette,
    ReducedMotion,
    ThemeLook,
    ThemeMode,
)
from gorbusha.features.identity.domain.phone_tabs import (
    PHONE_TABS_MAX,
    PHONE_TABS_MIN,
    AdminSection,
    PhoneTabs,
    PhoneTabsChanges,
    StoreSection,
    SupplierSection,
)

BAR_LENGTH: Final = Field(min_length=PHONE_TABS_MIN, max_length=PHONE_TABS_MAX)
SupplierBar = Annotated[tuple[SupplierSection, ...], BAR_LENGTH]
StoreBar = Annotated[tuple[StoreSection, ...], BAR_LENGTH]
AdminBar = Annotated[tuple[AdminSection, ...], BAR_LENGTH]

# Кабинет сохраняет изменения с паузой, так что 60 записей в минуту — с большим запасом.
WRITE_LIMIT: Final = RateLimit("identity.appearance", 60, timedelta(minutes=1), 20)


class ThemeLookOut(BaseModel):
    """The colours and the typeface of one theme."""

    palette: Palette
    accent: Accent = Field(description="`palette` keeps the palette's own accent.")
    font: Font


class PhoneTabsOut(BaseModel):
    """The sections in the phone's bottom bar of each panel, in the order shown."""

    supplier: SupplierBar
    store: StoreBar
    admin: AdminBar


class AppearanceOut(BaseModel):
    """Settings > Appearance as saved."""

    interface_font_size: int = Field(ge=INTERFACE_FONT_MIN, le=INTERFACE_FONT_MAX)
    code_font_size: int = Field(ge=CODE_FONT_MIN, le=CODE_FONT_MAX)
    reduced_motion: ReducedMotion
    theme_mode: ThemeMode
    separate_themes: bool = Field(
        description="False: the light look serves both themes; true: `dark` is used in dark."
    )
    light: ThemeLookOut
    dark: ThemeLookOut
    streamer_mode: bool = Field(description="Numbers and charts are blurred on screen.")
    diff_markers: DiffMarkers
    phone_tabs: PhoneTabsOut
    revision: int = Field(ge=0, description="Grows with every saved change; 0: never saved.")
    updated_at: datetime | None


class ThemeLookPatch(BaseModel):
    """The fields of one theme's look to change."""

    model_config = ConfigDict(extra="forbid")

    palette: Palette | None = None
    accent: Accent | None = None
    font: Font | None = None


class PhoneTabsPatch(BaseModel):
    """The panels whose bottom bar to replace, each with one to five different sections."""

    model_config = ConfigDict(extra="forbid")

    supplier: SupplierBar | None = None
    store: StoreBar | None = None
    admin: AdminBar | None = None


class AppearancePatch(BaseModel):
    """The fields to change; a field left out or `null` keeps its value."""

    model_config = ConfigDict(extra="forbid")

    interface_font_size: int | None = Field(
        default=None, ge=INTERFACE_FONT_MIN, le=INTERFACE_FONT_MAX
    )
    code_font_size: int | None = Field(default=None, ge=CODE_FONT_MIN, le=CODE_FONT_MAX)
    reduced_motion: ReducedMotion | None = None
    theme_mode: ThemeMode | None = None
    separate_themes: bool | None = None
    light: ThemeLookPatch | None = None
    dark: ThemeLookPatch | None = None
    streamer_mode: bool | None = None
    diff_markers: DiffMarkers | None = None
    phone_tabs: PhoneTabsPatch | None = None


def look_out(look: ThemeLook) -> ThemeLookOut:
    """The contract's shape of one look."""
    return ThemeLookOut(palette=look.palette, accent=look.accent, font=look.font)


def tabs_out(tabs: PhoneTabs) -> PhoneTabsOut:
    """The contract's shape of the bottom bars."""
    return PhoneTabsOut(supplier=tabs.supplier, store=tabs.store, admin=tabs.admin)


def appearance_out(stored: StoredAppearance) -> AppearanceOut:
    """The contract's shape of the settings."""
    value = stored.appearance
    return AppearanceOut(
        interface_font_size=value.interface_font_size,
        code_font_size=value.code_font_size,
        reduced_motion=value.reduced_motion,
        theme_mode=value.theme_mode,
        separate_themes=value.separate_themes,
        light=look_out(value.light),
        dark=look_out(value.dark),
        streamer_mode=value.streamer_mode,
        diff_markers=value.diff_markers,
        phone_tabs=tabs_out(value.phone_tabs),
        revision=stored.revision,
        updated_at=stored.updated_at,
    )


def look_changes(body: ThemeLookPatch) -> LookChanges:
    """The fields of a look the body names."""
    changes = LookChanges()
    if body.palette is not None:
        changes["palette"] = body.palette
    if body.accent is not None:
        changes["accent"] = body.accent
    if body.font is not None:
        changes["font"] = body.font
    return changes


def tabs_changes(body: PhoneTabsPatch) -> PhoneTabsChanges:
    """The bottom bars the body names."""
    changes = PhoneTabsChanges()
    if body.supplier is not None:
        changes["supplier"] = body.supplier
    if body.store is not None:
        changes["store"] = body.store
    if body.admin is not None:
        changes["admin"] = body.admin
    return changes


def appearance_changes(body: AppearancePatch) -> AppearanceChanges:
    """The fields the body names; a `null` changes nothing."""
    # Скалярные поля модели совпадают с полями изменения по имени и типу; составные — отдельно.
    changes = cast(
        "AppearanceChanges",
        body.model_dump(exclude_none=True, exclude={"light", "dark", "phone_tabs"}),
    )
    if body.light is not None:
        changes["light"] = look_changes(body.light)
    if body.dark is not None:
        changes["dark"] = look_changes(body.dark)
    if body.phone_tabs is not None:
        changes["phone_tabs"] = tabs_changes(body.phone_tabs)
    return changes


def build_appearance_router(
    appearances: Appearances, ports: PortDirectory, limiter: RateLimiter
) -> APIRouter:
    """Settings > Appearance of the signed-in person."""
    router = APIRouter(prefix="/v1/me/appearance", tags=["me"])
    signed_in = bearer_principal(ports)
    person = Annotated[Principal, Depends(signed_in)]

    async def subject(principal: person) -> str:
        return str(principal.user_id)

    writes = [Depends(rate_limited(limiter, WRITE_LIMIT, subject))]

    @router.get("")
    async def read_appearance(principal: person) -> AppearanceOut:
        """Your Settings > Appearance; the defaults at revision 0 until you change one."""
        return appearance_out(await appearances.read(principal))

    @router.patch("", dependencies=writes)
    async def change_appearance(principal: person, body: AppearancePatch) -> AppearanceOut:
        """Change some of your Settings > Appearance; the answer is all of them as saved."""
        return appearance_out(await appearances.change(principal, appearance_changes(body)))

    @router.delete("", dependencies=writes)
    async def restore_appearance(principal: person) -> AppearanceOut:
        """Restore every setting to its default; the answer is the settings as saved."""
        return appearance_out(await appearances.restore_defaults(principal))

    return router
