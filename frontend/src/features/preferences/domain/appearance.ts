import type { components } from "@/lib/api/generated/schema";

// Относительные пути: домен читает и сборка (boot-скрипт), где алиаса @ ещё нет.
import { THEME_MODE_VALUES, THEME_PRESET_VALUES } from "../../../lib/preferences/theme";
import { fontKeys } from "./fonts";
import { mergeTabs, PHONE_TABS_DEFAULT, parsePhoneTabs } from "./phone-tabs";

/** Settings › Appearance as the server keeps it (`/v1/me/appearance`, identity). */
export type Appearance = Omit<components["schemas"]["AppearanceOut"], "revision" | "updated_at">;
export type AppearancePatch = components["schemas"]["AppearancePatch"];
export type ThemeLook = components["schemas"]["ThemeLookOut"];
export type ThemeLookPatch = components["schemas"]["ThemeLookPatch"];
export type ReducedMotion = components["schemas"]["ReducedMotion"];
export type DiffMarkers = components["schemas"]["DiffMarkers"];
export type Accent = components["schemas"]["Accent"];

/** Сохранённые настройки с ревизией сервера: 0 — человек их ещё не менял. */
export type StoredAppearance = { appearance: Appearance; revision: number };

export const INTERFACE_FONT = { min: 12, max: 20, step: 1, defaultValue: 14 } as const;
export const CODE_FONT = { min: 10, max: 20, step: 1, defaultValue: 12 } as const;
export const REDUCED_MOTION_VALUES = ["system", "on", "off"] as const satisfies readonly ReducedMotion[];
export const DIFF_MARKER_VALUES = ["color", "signs"] as const satisfies readonly DiffMarkers[];
export const ACCENT_VALUES = [
  "palette",
  "blue",
  "violet",
  "green",
  "orange",
  "rose",
] as const satisfies readonly Accent[];

const DEFAULT_LOOK: ThemeLook = { palette: "default", accent: "palette", font: "geist" };

export const APPEARANCE_DEFAULTS: Appearance = {
  interface_font_size: INTERFACE_FONT.defaultValue,
  code_font_size: CODE_FONT.defaultValue,
  reduced_motion: "system",
  theme_mode: "light",
  separate_themes: false,
  light: DEFAULT_LOOK,
  dark: DEFAULT_LOOK,
  streamer_mode: false,
  diff_markers: "color",
  phone_tabs: PHONE_TABS_DEFAULT,
};

/** Набор, который действует сейчас: тёмный — только если темы разделены и показана тёмная. */
export function activeLook(appearance: Appearance, dark: boolean): ThemeLook {
  return appearance.separate_themes && dark ? appearance.dark : appearance.light;
}

/** Размер шрифта, приведённый к целому в границах: ввод с клавиатуры может выйти за них. */
export function clampSize(value: number, bounds: { min: number; max: number }): number {
  if (!Number.isFinite(value)) return bounds.min;
  return Math.min(bounds.max, Math.max(bounds.min, Math.round(value)));
}

function mergeLook(look: ThemeLook, patch: ThemeLookPatch | null | undefined): ThemeLook {
  if (!patch) return look;
  return {
    palette: patch.palette ?? look.palette,
    accent: patch.accent ?? look.accent,
    font: patch.font ?? look.font,
  };
}

/** Настройки после изменения — так же, как их сохранит сервер: `null` и пропуск ничего не меняют. */
export function applyPatch(appearance: Appearance, patch: AppearancePatch): Appearance {
  return {
    interface_font_size: patch.interface_font_size ?? appearance.interface_font_size,
    code_font_size: patch.code_font_size ?? appearance.code_font_size,
    reduced_motion: patch.reduced_motion ?? appearance.reduced_motion,
    theme_mode: patch.theme_mode ?? appearance.theme_mode,
    separate_themes: patch.separate_themes ?? appearance.separate_themes,
    light: mergeLook(appearance.light, patch.light),
    dark: mergeLook(appearance.dark, patch.dark),
    streamer_mode: patch.streamer_mode ?? appearance.streamer_mode,
    diff_markers: patch.diff_markers ?? appearance.diff_markers,
    phone_tabs: mergeTabs(appearance.phone_tabs, patch.phone_tabs),
  };
}

/** Два изменения в одно: позднее поле побеждает, наборы тем и нижние панели сливаются по полям. */
export function mergePatches(earlier: AppearancePatch, later: AppearancePatch): AppearancePatch {
  const merged: AppearancePatch = { ...earlier, ...later };
  if (earlier.light || later.light) merged.light = { ...earlier.light, ...later.light };
  if (earlier.dark || later.dark) merged.dark = { ...earlier.dark, ...later.dark };
  if (earlier.phone_tabs || later.phone_tabs) merged.phone_tabs = { ...earlier.phone_tabs, ...later.phone_tabs };
  return merged;
}

const oneOf = <T extends string>(values: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (values as readonly string[]).includes(value);

const sizeIn = (value: unknown, bounds: { min: number; max: number }): value is number =>
  typeof value === "number" && Number.isInteger(value) && value >= bounds.min && value <= bounds.max;

function lookOf(value: unknown): ThemeLook | null {
  if (typeof value !== "object" || value === null) return null;
  const look = value as Record<string, unknown>;
  if (!oneOf(THEME_PRESET_VALUES, look.palette) || !oneOf(ACCENT_VALUES, look.accent) || !oneOf(fontKeys, look.font))
    return null;
  return { palette: look.palette, accent: look.accent, font: look.font };
}

/**
 * Разбирает настройки из кеша браузера или из чужой вкладки: любое поле не из контракта делает запись
 * негодной целиком, чтобы испорченный кеш не показал внешний вид, которого сервер никогда не сохранял.
 * Исключение — нижняя панель: её негодный набор заменяется обычным (`parsePhoneTabs`).
 */
export function parseStoredAppearance(value: unknown): StoredAppearance | null {
  if (typeof value !== "object" || value === null) return null;
  const { appearance, revision } = value as { appearance?: Record<string, unknown>; revision?: unknown };
  if (!appearance || typeof revision !== "number" || !Number.isInteger(revision) || revision < 0) return null;
  const light = lookOf(appearance.light);
  const dark = lookOf(appearance.dark);
  if (
    !light ||
    !dark ||
    !sizeIn(appearance.interface_font_size, INTERFACE_FONT) ||
    !sizeIn(appearance.code_font_size, CODE_FONT) ||
    !oneOf(REDUCED_MOTION_VALUES, appearance.reduced_motion) ||
    !oneOf(THEME_MODE_VALUES, appearance.theme_mode) ||
    !oneOf(DIFF_MARKER_VALUES, appearance.diff_markers) ||
    typeof appearance.separate_themes !== "boolean" ||
    typeof appearance.streamer_mode !== "boolean"
  )
    return null;
  return {
    revision,
    appearance: {
      interface_font_size: appearance.interface_font_size,
      code_font_size: appearance.code_font_size,
      reduced_motion: appearance.reduced_motion,
      theme_mode: appearance.theme_mode,
      separate_themes: appearance.separate_themes,
      light,
      dark,
      streamer_mode: appearance.streamer_mode,
      diff_markers: appearance.diff_markers,
      phone_tabs: parsePhoneTabs(appearance.phone_tabs),
    },
  };
}
