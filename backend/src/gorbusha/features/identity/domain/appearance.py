"""Settings > Appearance: how the cabinet looks for one person, on every panel and device.

A person who never opened the section keeps the defaults: a 14 px interface, 12 px code,
motion as the system asks, the light theme, one look for both themes, streamer mode off,
colour diff markers and the standard sections in the phone's bottom bar. The closed sets
below are the cabinet's own: its palettes, accents and fonts, which the cabinet and the
database list too. A change names some fields and keeps the rest; a value outside a set or a
size outside its range is refused as a whole.
"""

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Final, TypedDict

from gorbusha.features.identity.domain.phone_tabs import (
    PhoneTabs,
    PhoneTabsChanges,
    changed_tabs,
    well_formed,
)

INTERFACE_FONT_MIN: Final = 12
INTERFACE_FONT_MAX: Final = 20
INTERFACE_FONT_DEFAULT: Final = 14
CODE_FONT_MIN: Final = 10
CODE_FONT_MAX: Final = 20
CODE_FONT_DEFAULT: Final = 12


class ThemeMode(StrEnum):
    """Which theme the cabinet shows."""

    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


class ReducedMotion(StrEnum):
    """Whether the cabinet keeps its optional motion."""

    SYSTEM = "system"
    ON = "on"
    OFF = "off"


class DiffMarkers(StrEnum):
    """How a comparison marks what was added and removed."""

    COLOR = "color"
    SIGNS = "signs"


class Palette(StrEnum):
    """The cabinet's colour palettes (its theme presets)."""

    DEFAULT = "default"
    BRUTALIST = "brutalist"
    SOFT_POP = "soft-pop"
    TANGERINE = "tangerine"


class Accent(StrEnum):
    """The accent colour; `palette` keeps the palette's own."""

    PALETTE = "palette"
    BLUE = "blue"
    VIOLET = "violet"
    GREEN = "green"
    ORANGE = "orange"
    ROSE = "rose"


class Font(StrEnum):
    """The interface typefaces the cabinet ships."""

    GEIST = "geist"
    INTER = "inter"
    NOTO_SANS = "notoSans"
    NUNITO_SANS = "nunitoSans"
    FIGTREE = "figtree"
    ROBOTO = "roboto"
    RALEWAY = "raleway"
    DM_SANS = "dmSans"
    PUBLIC_SANS = "publicSans"
    OUTFIT = "outfit"
    GEIST_MONO = "geistMono"
    GEIST_PIXEL_SQUARE = "geistPixelSquare"
    JETBRAINS_MONO = "jetBrainsMono"
    NOTO_SERIF = "notoSerif"
    ROBOTO_SLAB = "robotoSlab"
    MERRIWEATHER = "merriweather"
    LORA = "lora"
    PLAYFAIR_DISPLAY = "playfairDisplay"


class AppearanceRuleError(ValueError):
    """A size or a bottom bar breaks its rule; `code` is the API's error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class ThemeLook:
    """The colours and the typeface of one theme."""

    palette: Palette = Palette.DEFAULT
    accent: Accent = Accent.PALETTE
    font: Font = Font.GEIST


@dataclass(frozen=True, slots=True)
class Appearance:
    """Settings > Appearance; the defaults are a person who never changed it."""

    interface_font_size: int = INTERFACE_FONT_DEFAULT
    code_font_size: int = CODE_FONT_DEFAULT
    reduced_motion: ReducedMotion = ReducedMotion.SYSTEM
    theme_mode: ThemeMode = ThemeMode.LIGHT
    # Выключено — светлый набор служит обеим темам; палитры сами подстраиваются под тёмную.
    separate_themes: bool = False
    light: ThemeLook = field(default_factory=ThemeLook)
    dark: ThemeLook = field(default_factory=ThemeLook)
    streamer_mode: bool = False
    diff_markers: DiffMarkers = DiffMarkers.COLOR
    phone_tabs: PhoneTabs = field(default_factory=PhoneTabs)


class LookChanges(TypedDict, total=False):
    """The fields of one theme's look a change names."""

    palette: Palette
    accent: Accent
    font: Font


class AppearanceChanges(TypedDict, total=False):
    """The fields of Settings > Appearance a change names; the others stay."""

    interface_font_size: int
    code_font_size: int
    reduced_motion: ReducedMotion
    theme_mode: ThemeMode
    separate_themes: bool
    light: LookChanges
    dark: LookChanges
    streamer_mode: bool
    diff_markers: DiffMarkers
    phone_tabs: PhoneTabsChanges


def checked(appearance: Appearance) -> Appearance:
    """The settings if both sizes are in their ranges and every bottom bar is well formed."""
    if not INTERFACE_FONT_MIN <= appearance.interface_font_size <= INTERFACE_FONT_MAX:
        raise AppearanceRuleError("interface_font_size_out_of_range")
    if not CODE_FONT_MIN <= appearance.code_font_size <= CODE_FONT_MAX:
        raise AppearanceRuleError("code_font_size_out_of_range")
    tabs = appearance.phone_tabs
    if not all(well_formed(bar) for bar in (tabs.supplier, tabs.store, tabs.admin)):
        raise AppearanceRuleError("phone_tabs_malformed")
    return appearance


def changed_look(current: ThemeLook, changes: LookChanges) -> ThemeLook:
    """One theme's look with the named fields replaced."""
    return ThemeLook(
        palette=changes.get("palette", current.palette),
        accent=changes.get("accent", current.accent),
        font=changes.get("font", current.font),
    )


def changed(current: Appearance, changes: AppearanceChanges) -> Appearance:
    """The settings with the named fields replaced, checked as a whole."""
    return checked(
        replace(
            current,
            interface_font_size=changes.get("interface_font_size", current.interface_font_size),
            code_font_size=changes.get("code_font_size", current.code_font_size),
            reduced_motion=changes.get("reduced_motion", current.reduced_motion),
            theme_mode=changes.get("theme_mode", current.theme_mode),
            separate_themes=changes.get("separate_themes", current.separate_themes),
            light=changed_look(current.light, changes.get("light", LookChanges())),
            dark=changed_look(current.dark, changes.get("dark", LookChanges())),
            streamer_mode=changes.get("streamer_mode", current.streamer_mode),
            diff_markers=changes.get("diff_markers", current.diff_markers),
            phone_tabs=changed_tabs(
                current.phone_tabs, changes.get("phone_tabs", PhoneTabsChanges())
            ),
        )
    )
