import { createStore } from "zustand/vanilla";

import type { ResolvedThemeMode } from "@/lib/preferences/theme";

import { APPEARANCE_DEFAULTS, type Appearance } from "../domain/appearance";

/**
 * Откуда показанные настройки: `pending` — режим стримера ещё неизвестен (нет кеша, сервер не ответил), числа
 * скрыты; `cached` — из кеша браузера до ответа сервера; `synced` — сервер ответил; `signed-out` — гость.
 */
export type AppearanceStatus = "pending" | "cached" | "synced" | "signed-out";

export type AppearanceState = {
  /** То, что видно на экране: ответ сервера плюс ещё не сохранённые изменения этой вкладки. */
  appearance: Appearance;
  /** Ревизия последнего принятого ответа сервера; ответ со старшей ревизией не принимается. */
  revision: number;
  status: AppearanceStatus;
  resolvedTheme: ResolvedThemeMode;
  /** Последнее сохранение не удалось: раздел настроек показывает это рядом с кнопкой сброса. */
  saveFailed: boolean;
};

/** Один store на вкладку: охрана панели, провайдеры и раздел настроек читают одно состояние. */
export const appearanceStore = createStore<AppearanceState>()(() => ({
  appearance: APPEARANCE_DEFAULTS,
  revision: 0,
  status: "pending",
  resolvedTheme: "light",
  saveFailed: false,
}));

/** Числа скрыты: режим стримера включён или его состояние ещё не известно. */
export function isMasked(state: AppearanceState): boolean {
  return state.appearance.streamer_mode || state.status === "pending";
}
