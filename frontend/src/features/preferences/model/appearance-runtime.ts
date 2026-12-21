import { beforeSignOut } from "@/lib/before-sign-out";
import { setMotionPreference } from "@/lib/motion-preference";

import { APPEARANCE_DEFAULTS, applyPatch, parseStoredAppearance } from "../domain/appearance";
import { APPEARANCE_CACHE_KEY } from "../domain/appearance-cache";
import {
  appearanceEngine,
  flushAppearance,
  forgetAppearance,
  readAppearanceCache,
  receiveAppearance,
  refreshAppearance,
  writeAppearanceCache,
} from "./appearance-actions";
import { type AppearanceState, appearanceStore, isMasked } from "./appearance-store";
import { applyAppearance, type StreamerMask, subscribeToSystemTheme } from "./apply-appearance";
import { legacyAppearancePatch } from "./legacy-appearance";
import { setProtection } from "./streamer-protection-loader";

let started = false;

/** Что показывает <html>: человек включил режим, режим ещё не известен или скрывать нечего. */
function maskOf(state: AppearanceState): StreamerMask {
  if (state.appearance.streamer_mode) return "on";
  return state.status === "pending" ? "pending" : null;
}

/** Настройки, с которыми boot-скрипт нарисовал первый кадр: кеш, иначе прежние cookie поверх умолчаний. */
function hydrate() {
  const cached = readAppearanceCache();
  if (cached) {
    appearanceStore.setState({ appearance: cached.appearance, revision: cached.revision, status: "cached" });
    return;
  }
  const legacy = legacyAppearancePatch();
  appearanceStore.setState({ appearance: legacy ? applyPatch(APPEARANCE_DEFAULTS, legacy) : APPEARANCE_DEFAULTS });
}

/**
 * Запускает внешний вид один раз на вкладку, до первой отрисовки React: каждое изменение store сразу
 * переносится на <html> (CSS делает остальное), в кеш браузера и в выбор движения для анимаций на JS; режим
 * стримера включает размытие чисел и защиту подсказок и копирования. Другие вкладки узнают о смене через
 * кеш (событие `storage`), другие устройства — при возвращении на вкладку.
 */
export function startAppearance(): void {
  if (started || typeof window === "undefined") return;
  started = true;
  hydrate();
  // Движок синхронизации грузится сразу, параллельно с сессией: охрана панели вот-вот его попросит.
  void appearanceEngine().catch(() => undefined);

  const render = (state: AppearanceState) => {
    const resolvedTheme = applyAppearance(state.appearance, maskOf(state));
    if (resolvedTheme !== state.resolvedTheme) appearanceStore.setState({ resolvedTheme });
    setMotionPreference(state.appearance.reduced_motion);
    setProtection(isMasked(state));
    if (state.status === "synced") writeAppearanceCache({ appearance: state.appearance, revision: state.revision });
  };
  render(appearanceStore.getState());
  appearanceStore.subscribe(render);
  subscribeToSystemTheme(() => render(appearanceStore.getState()));

  window.addEventListener("storage", (event) => {
    if (event.key !== APPEARANCE_CACHE_KEY || event.newValue === null) return;
    try {
      const stored = parseStoredAppearance(JSON.parse(event.newValue));
      if (stored) receiveAppearance(stored);
    } catch {
      // Чужая запись под тем же ключом не мешает: эта вкладка остаётся с тем, что показывала.
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") void flushAppearance();
    else refreshAppearance();
  });
  window.addEventListener("pagehide", () => void flushAppearance());
  beforeSignOut(async () => {
    await flushAppearance();
    forgetAppearance();
  });
}
