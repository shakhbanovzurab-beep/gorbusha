import { describe, expect, expectTypeOf, it } from "vitest";

import type { components } from "@/lib/api/generated/schema";

import type { THEME_MODE_VALUES, THEME_PRESET_VALUES } from "../../../lib/preferences/theme";
import {
  type ACCENT_VALUES,
  APPEARANCE_DEFAULTS,
  activeLook,
  applyPatch,
  CODE_FONT,
  clampSize,
  type DIFF_MARKER_VALUES,
  INTERFACE_FONT,
  mergePatches,
  parseStoredAppearance,
  type REDUCED_MOTION_VALUES,
} from "./appearance";
import type { fontKeys } from "./fonts";

type Schemas = components["schemas"];

describe("appearance values", () => {
  it("lists exactly the values of the API contract", () => {
    expectTypeOf<(typeof ACCENT_VALUES)[number]>().toEqualTypeOf<Schemas["Accent"]>();
    expectTypeOf<(typeof REDUCED_MOTION_VALUES)[number]>().toEqualTypeOf<Schemas["ReducedMotion"]>();
    expectTypeOf<(typeof DIFF_MARKER_VALUES)[number]>().toEqualTypeOf<Schemas["DiffMarkers"]>();
    expectTypeOf<(typeof fontKeys)[number]>().toEqualTypeOf<Schemas["Font"]>();
    expectTypeOf<(typeof THEME_PRESET_VALUES)[number]>().toEqualTypeOf<Schemas["Palette"]>();
    expectTypeOf<(typeof THEME_MODE_VALUES)[number]>().toEqualTypeOf<Schemas["ThemeMode"]>();
  });

  it("keeps the sizes the server accepts", () => {
    expect([INTERFACE_FONT.min, INTERFACE_FONT.max, INTERFACE_FONT.defaultValue]).toEqual([12, 20, 14]);
    expect([CODE_FONT.min, CODE_FONT.max, CODE_FONT.defaultValue]).toEqual([10, 20, 12]);
    expect(clampSize(25, INTERFACE_FONT)).toBe(20);
    expect(clampSize(9.6, CODE_FONT)).toBe(10);
    expect(clampSize(Number.NaN, INTERFACE_FONT)).toBe(12);
  });
});

describe("changes", () => {
  it("applies the named fields and merges a theme's look by field", () => {
    const changed = applyPatch(APPEARANCE_DEFAULTS, { code_font_size: 16, dark: { accent: "rose" }, theme_mode: null });

    expect(changed.code_font_size).toBe(16);
    expect(changed.theme_mode).toBe("light");
    expect(changed.dark).toEqual({ ...APPEARANCE_DEFAULTS.dark, accent: "rose" });
    expect(changed.light).toEqual(APPEARANCE_DEFAULTS.light);
  });

  it("merges two changes with the later one winning", () => {
    expect(
      mergePatches(
        { interface_font_size: 15, light: { palette: "brutalist" } },
        { interface_font_size: 17, light: { font: "inter" } },
      ),
    ).toEqual({ interface_font_size: 17, light: { palette: "brutalist", font: "inter" } });
  });

  it("uses the dark look only when the themes are set apart", () => {
    const apart = { ...APPEARANCE_DEFAULTS, dark: { ...APPEARANCE_DEFAULTS.dark, palette: "tangerine" as const } };

    expect(activeLook(apart, true).palette).toBe("default");
    expect(activeLook({ ...apart, separate_themes: true }, true).palette).toBe("tangerine");
    expect(activeLook({ ...apart, separate_themes: true }, false).palette).toBe("default");
  });
});

describe("parseStoredAppearance", () => {
  const stored = { appearance: APPEARANCE_DEFAULTS, revision: 3 };

  // Строка — как её хранит localStorage: разбор идёт от текста, а не от готового объекта.
  const cached = `{"appearance":${JSON.stringify(APPEARANCE_DEFAULTS)},"revision":3}`;

  it("reads a cache the server wrote", () => {
    expect(parseStoredAppearance(JSON.parse(cached))).toEqual(stored);
  });

  it("refuses a cache with anything outside the contract as a whole", () => {
    const broken = [
      null,
      "streamer",
      { ...stored, revision: -1 },
      { ...stored, revision: 1.5 },
      { revision: 1 },
      { ...stored, appearance: { ...APPEARANCE_DEFAULTS, interface_font_size: 30 } },
      { ...stored, appearance: { ...APPEARANCE_DEFAULTS, streamer_mode: "yes" } },
      { ...stored, appearance: { ...APPEARANCE_DEFAULTS, reduced_motion: "maybe" } },
      { ...stored, appearance: { ...APPEARANCE_DEFAULTS, light: { palette: "neon", accent: "blue", font: "inter" } } },
      { ...stored, appearance: { ...APPEARANCE_DEFAULTS, dark: undefined } },
    ];
    for (const value of broken) expect(parseStoredAppearance(value)).toBeNull();
  });
});
