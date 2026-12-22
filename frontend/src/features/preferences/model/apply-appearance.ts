import type { ResolvedThemeMode, ThemeMode } from "@/lib/preferences/theme";

import { type Appearance, activeLook, INTERFACE_FONT } from "../domain/appearance";

/** Режим маскировки на <html>: включён человеком, ждёт ответа сервера или выключен. */
export type StreamerMask = "on" | "pending" | null;

const DARK_QUERY = "(prefers-color-scheme: dark)";

export function systemPrefersDark(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.(DARK_QUERY).matches === true;
}

export function resolveTheme(mode: ThemeMode): ResolvedThemeMode {
  if (mode === "system") return systemPrefersDark() ? "dark" : "light";
  return mode;
}

/** Атрибут ставится, только если значение изменилось: лишняя запись перезапускает пересчёт стилей. */
function setAttribute(root: HTMLElement, name: string, value: string | null) {
  if (value === null) {
    if (root.hasAttribute(name)) root.removeAttribute(name);
  } else if (root.getAttribute(name) !== value) {
    root.setAttribute(name, value);
  }
}

function setProperty(root: HTMLElement, name: string, value: string) {
  if (root.style.getPropertyValue(name) !== value) root.style.setProperty(name, value);
}

/**
 * Переносит внешний вид на <html> — так же, как boot-скрипт до первого кадра. Всё остальное делает CSS по
 * этим атрибутам и переменным, поэтому смена настройки не перерисовывает React-дерево.
 */
export function applyAppearance(appearance: Appearance, mask: StreamerMask): ResolvedThemeMode {
  const root = document.documentElement;
  const resolved = resolveTheme(appearance.theme_mode);
  const dark = resolved === "dark";
  if (root.classList.contains("dark") !== dark) {
    // Смена темы — без переходов цветов: иначе весь экран секунду переливается.
    root.classList.add("disable-transitions");
    root.classList.toggle("dark", dark);
    requestAnimationFrame(() => root.classList.remove("disable-transitions"));
  }
  root.style.colorScheme = resolved;
  const look = activeLook(appearance, dark);
  setAttribute(root, "data-theme-mode", appearance.theme_mode);
  setAttribute(root, "data-theme-preset", look.palette);
  setAttribute(root, "data-accent", look.accent);
  setAttribute(root, "data-font", look.font);
  setAttribute(root, "data-reduced-motion", appearance.reduced_motion);
  setAttribute(root, "data-diff-markers", appearance.diff_markers);
  setAttribute(root, "data-streamer", mask);
  setProperty(root, "--ui-font-scale", String(appearance.interface_font_size / INTERFACE_FONT.defaultValue));
  setProperty(root, "--code-font-size", `${appearance.code_font_size}px`);
  followThemeColor(root);
  return resolved;
}

/** Системная панель телефона и окна PWA красится в фон кабинета, а не в постоянный чёрный. */
function followThemeColor(root: HTMLElement) {
  const meta = document.querySelector('meta[name="theme-color"]');
  const background = getComputedStyle(root).getPropertyValue("--background").trim();
  if (meta && background && meta.getAttribute("content") !== background) meta.setAttribute("content", background);
}

/** Подписка на смену системной темы; нужна, пока выбрана «Системная». */
export function subscribeToSystemTheme(onChange: () => void): () => void {
  const media = window.matchMedia?.(DARK_QUERY);
  if (!media) return () => undefined;
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}
