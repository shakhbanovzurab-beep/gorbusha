import { THEME_MODE_VALUES, THEME_PRESET_VALUES } from "../../../lib/preferences/theme";
import {
  ACCENT_VALUES,
  APPEARANCE_DEFAULTS,
  CODE_FONT,
  DIFF_MARKER_VALUES,
  INTERFACE_FONT,
  REDUCED_MOTION_VALUES,
} from "./appearance";
import { APPEARANCE_CACHE_KEY, LEGACY_COOKIES } from "./appearance-cache";
import { fontKeys } from "./fonts";
import { PREFERENCE_REGISTRY } from "./registry";

const APPEARANCE_RULES = {
  modes: THEME_MODE_VALUES,
  palettes: THEME_PRESET_VALUES,
  accents: ACCENT_VALUES,
  fonts: fontKeys,
  motion: REDUCED_MOTION_VALUES,
  markers: DIFF_MARKER_VALUES,
  ui: INTERFACE_FONT,
  code: CODE_FONT,
};

/**
 * Код, который index.html выполняет до первой отрисовки. Раскладка — из cookie по реестру. Внешний вид —
 * из кеша последнего ответа сервера: тема, набор темы, размеры шрифтов, движение, маркеры различий и режим
 * стримера ставятся на <html> до первого кадра. Без годного кеша (новый браузер, выход из аккаунта) числа
 * скрыты (`data-streamer="pending"`), пока охрана панели не получит настройки с сервера. Встраивается
 * плагином сборки (tooling/boot-script.ts); единственный встроенный скрипт настроек.
 */
export function preferenceBootScript(): string {
  return `
    (function () {
      var root = document.documentElement;
      function readCookie(name) {
        var match = document.cookie.split("; ").find(function (c) { return c.startsWith(name + "="); });
        return match ? decodeURIComponent(match.split("=")[1]) : null;
      }
      try {
        var REGISTRY = ${JSON.stringify(PREFERENCE_REGISTRY)};
        Object.keys(REGISTRY).forEach(function (key) {
          var definition = REGISTRY[key];
          var value = readCookie(key);
          root.setAttribute(definition.attribute, definition.values.indexOf(value) >= 0 ? value : definition.defaultValue);
        });
      } catch (e) {
        console.warn("preference boot script:", e);
      }
      var pending = true;
      var look = ${JSON.stringify(APPEARANCE_DEFAULTS)};
      var RULES = ${JSON.stringify(APPEARANCE_RULES)};
      try {
        function known(list, value) { return list.indexOf(value) >= 0; }
        function size(value, bounds) {
          return typeof value === "number" && value % 1 === 0 && value >= bounds.min && value <= bounds.max;
        }
        function goodLook(l) {
          return !!l && known(RULES.palettes, l.palette) && known(RULES.accents, l.accent) && known(RULES.fonts, l.font);
        }
        var stored = JSON.parse(window.localStorage.getItem(${JSON.stringify(APPEARANCE_CACHE_KEY)}) || "null");
        var a = stored && stored.appearance;
        if (a && size(a.interface_font_size, RULES.ui) && size(a.code_font_size, RULES.code) &&
            known(RULES.modes, a.theme_mode) && known(RULES.motion, a.reduced_motion) &&
            known(RULES.markers, a.diff_markers) && goodLook(a.light) && goodLook(a.dark) &&
            typeof a.streamer_mode === "boolean" && typeof a.separate_themes === "boolean") {
          look = a;
          pending = false;
        } else {
          var LEGACY = ${JSON.stringify(LEGACY_COOKIES)};
          var mode = readCookie(LEGACY.themeMode);
          var preset = readCookie(LEGACY.themePreset);
          var font = readCookie(LEGACY.font);
          if (known(RULES.modes, mode)) look.theme_mode = mode;
          if (known(RULES.palettes, preset)) look.light = Object.assign({}, look.light, { palette: preset });
          if (known(RULES.fonts, font)) look.light = Object.assign({}, look.light, { font: font });
        }
      } catch (e) {
        console.warn("appearance boot script:", e);
      }
      var dark = look.theme_mode === "dark" ||
        (look.theme_mode === "system" && !!window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
      var active = look.separate_themes && dark ? look.dark : look.light;
      root.classList.toggle("dark", dark);
      root.style.colorScheme = dark ? "dark" : "light";
      root.setAttribute("data-theme-mode", look.theme_mode);
      root.setAttribute("data-theme-preset", active.palette);
      root.setAttribute("data-accent", active.accent);
      root.setAttribute("data-font", active.font);
      root.setAttribute("data-reduced-motion", look.reduced_motion);
      root.setAttribute("data-diff-markers", look.diff_markers);
      root.style.setProperty("--ui-font-scale", String(look.interface_font_size / RULES.ui.defaultValue));
      root.style.setProperty("--code-font-size", look.code_font_size + "px");
      if (pending) root.setAttribute("data-streamer", "pending");
      else if (look.streamer_mode) root.setAttribute("data-streamer", "on");
    })();
  `;
}
