"""Settings > Appearance: the rules of a change, without a database."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gorbusha.features.identity.domain.appearance import (
    CODE_FONT_MAX,
    CODE_FONT_MIN,
    INTERFACE_FONT_MAX,
    INTERFACE_FONT_MIN,
    Accent,
    Appearance,
    AppearanceChanges,
    AppearanceRuleError,
    DiffMarkers,
    Font,
    LookChanges,
    Palette,
    ReducedMotion,
    ThemeLook,
    ThemeMode,
    changed,
)
from gorbusha.features.identity.domain.phone_tabs import (
    PHONE_TABS_MAX,
    AdminSection,
    PhoneTabs,
    StoreSection,
    SupplierSection,
)

looks = st.fixed_dictionaries(
    {},
    optional={
        "palette": st.sampled_from(Palette),
        "accent": st.sampled_from(Accent),
        "font": st.sampled_from(Font),
    },
)
tabs = st.fixed_dictionaries(
    {},
    optional={
        panel: st.lists(
            st.sampled_from(sections), min_size=1, max_size=PHONE_TABS_MAX, unique=True
        ).map(tuple)
        for panel, sections in (
            ("supplier", SupplierSection),
            ("store", StoreSection),
            ("admin", AdminSection),
        )
    },
)
changes = st.fixed_dictionaries(
    {},
    optional={
        "interface_font_size": st.integers(INTERFACE_FONT_MIN, INTERFACE_FONT_MAX),
        "code_font_size": st.integers(CODE_FONT_MIN, CODE_FONT_MAX),
        "reduced_motion": st.sampled_from(ReducedMotion),
        "theme_mode": st.sampled_from(ThemeMode),
        "separate_themes": st.booleans(),
        "light": looks,
        "dark": looks,
        "streamer_mode": st.booleans(),
        "diff_markers": st.sampled_from(DiffMarkers),
        "phone_tabs": tabs,
    },
)


def test_the_defaults_are_the_ones_the_cabinet_starts_with() -> None:
    defaults = Appearance()

    assert (defaults.interface_font_size, defaults.code_font_size) == (14, 12)
    assert defaults.reduced_motion is ReducedMotion.SYSTEM
    assert defaults.theme_mode is ThemeMode.LIGHT
    assert defaults.separate_themes is False
    assert defaults.light == defaults.dark == ThemeLook(Palette.DEFAULT, Accent.PALETTE, Font.GEIST)
    assert defaults.streamer_mode is False
    assert defaults.diff_markers is DiffMarkers.COLOR


@given(changes)
def test_a_change_sets_what_it_names_and_keeps_the_rest(named: AppearanceChanges) -> None:
    before = Appearance(interface_font_size=16, streamer_mode=True)

    after = changed(before, named)

    for field, value in named.items():
        if field in {"light", "dark", "phone_tabs"}:
            continue
        assert getattr(after, field) == value
    themes = (
        (before.light, after.light, named.get("light", LookChanges())),
        (before.dark, after.dark, named.get("dark", LookChanges())),
    )
    for old, new, look_changes in themes:
        assert new.palette == look_changes.get("palette", old.palette)
        assert new.accent == look_changes.get("accent", old.accent)
        assert new.font == look_changes.get("font", old.font)
    bars = named.get("phone_tabs", {})
    for panel in ("supplier", "store", "admin"):
        assert getattr(after.phone_tabs, panel) == bars.get(panel, getattr(PhoneTabs(), panel))
    if "interface_font_size" not in named:
        assert after.interface_font_size == 16
    if "streamer_mode" not in named:
        assert after.streamer_mode is True


@given(changes)
def test_applying_a_change_twice_is_the_same_as_once(named: AppearanceChanges) -> None:
    once = changed(Appearance(), named)

    assert changed(once, named) == once


@pytest.mark.parametrize(
    ("named", "code"),
    [
        ({"interface_font_size": INTERFACE_FONT_MIN - 1}, "interface_font_size_out_of_range"),
        ({"interface_font_size": INTERFACE_FONT_MAX + 1}, "interface_font_size_out_of_range"),
        ({"code_font_size": CODE_FONT_MIN - 1}, "code_font_size_out_of_range"),
        ({"code_font_size": CODE_FONT_MAX + 1}, "code_font_size_out_of_range"),
        ({"phone_tabs": {"store": ()}}, "phone_tabs_malformed"),
        ({"phone_tabs": {"supplier": tuple(SupplierSection)[:6]}}, "phone_tabs_malformed"),
        ({"phone_tabs": {"admin": (AdminSection.USERS,) * 2}}, "phone_tabs_malformed"),
    ],
)
def test_a_value_that_breaks_its_rule_is_refused(named: AppearanceChanges, code: str) -> None:
    with pytest.raises(AppearanceRuleError) as refused:
        changed(Appearance(), named)

    assert refused.value.code == code
