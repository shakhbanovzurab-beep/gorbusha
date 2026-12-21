import { readClientCookie, setClientCookie } from "@/lib/cookie.client";
import { THEME_MODE_VALUES, THEME_PRESET_VALUES } from "@/lib/preferences/theme";

import { APPEARANCE_DEFAULTS, type AppearancePatch } from "../domain/appearance";
import { LEGACY_COOKIES } from "../domain/appearance-cache";
import { fontKeys } from "../domain/fonts";

const known = <T extends string>(values: readonly T[], value: string | null): value is T =>
  value !== null && (values as readonly string[]).includes(value);

/**
 * Тема, палитра и шрифт из cookie, где они жили до сервера, — только отличные от умолчаний. Переносятся один
 * раз, если человек ещё ничего не сохранял на сервере: так обновление не сбрасывает выбранную им тему.
 */
export function legacyAppearancePatch(): AppearancePatch | null {
  const mode = readClientCookie(LEGACY_COOKIES.themeMode);
  const palette = readClientCookie(LEGACY_COOKIES.themePreset);
  const font = readClientCookie(LEGACY_COOKIES.font);
  const patch: AppearancePatch = {};
  if (known(THEME_MODE_VALUES, mode) && mode !== APPEARANCE_DEFAULTS.theme_mode) patch.theme_mode = mode;
  const light: NonNullable<AppearancePatch["light"]> = {};
  if (known(THEME_PRESET_VALUES, palette) && palette !== APPEARANCE_DEFAULTS.light.palette) light.palette = palette;
  if (known(fontKeys, font) && font !== APPEARANCE_DEFAULTS.light.font) light.font = font;
  if (Object.keys(light).length > 0) patch.light = light;
  return Object.keys(patch).length > 0 ? patch : null;
}

/** Убрать прежние cookie: дальше настройки живут на сервере. */
export function dropLegacyCookies(): void {
  for (const name of Object.values(LEGACY_COOKIES)) {
    if (readClientCookie(name) !== null) setClientCookie(name, "", -1);
  }
}
