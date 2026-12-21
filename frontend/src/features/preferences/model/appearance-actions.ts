import {
  APPEARANCE_DEFAULTS,
  type AppearancePatch,
  parseStoredAppearance,
  type StoredAppearance,
} from "../domain/appearance";
import { APPEARANCE_CACHE_KEY } from "../domain/appearance-cache";
import { appearanceStore } from "./appearance-store";
import type { AppearanceSync } from "./appearance-sync";
import { dropLegacyCookies, legacyAppearancePatch } from "./legacy-appearance";
import { protectionReady } from "./streamer-protection-loader";

let engine: Promise<AppearanceSync> | null = null;

/** Движок синхронизации (отдельный чанк); первый вызов начинает его загрузку. */
export function appearanceEngine(): Promise<AppearanceSync> {
  engine ??= import("./appearance-engine").then(
    (module) => module.appearanceSync,
    (error: unknown) => {
      // Сеть подвела: следующий вызов попробует загрузить чанк снова.
      engine = null;
      throw error;
    },
  );
  return engine;
}
// Охрана панели уже читала настройки: значит, человек вошёл и повторное чтение не уведёт его на вход.
let signedIn = false;

/** Изменить внешний вид. Режим стримера сохраняется сразу, остальное — после короткой паузы. */
export function updateAppearance(patch: AppearancePatch): Promise<void> {
  return appearanceEngine().then((sync) => sync.update(patch, patch.streamer_mode !== undefined));
}

/** Вернуть все настройки внешнего вида по умолчанию. */
export function restoreAppearanceDefaults(): Promise<void> {
  return appearanceEngine().then((sync) => sync.restoreDefaults());
}

/** Отправить отложенные изменения сейчас (вкладку закрывают или прячут). */
export function flushAppearance(): Promise<void> {
  // Нечего отправлять, пока движок не загружен: изменения идут только через него.
  return engine !== null ? engine.then((sync) => sync.flush()) : Promise.resolve();
}

/**
 * Прочитать настройки с сервера — охрана панели ждёт этого до первой отрисовки страницы, поэтому режим
 * стримера известен раньше, чем появятся данные. Неудача не мешает войти: числа остаются скрытыми, если их
 * режим не известен ни из кеша, ни с сервера, и чтение повторится при возвращении на вкладку.
 */
export async function loadAppearance(): Promise<void> {
  signedIn = true;
  const sync = await appearanceEngine().catch(() => null);
  const loaded = sync ? await sync.load() : false;
  // Режим известен (или остаётся неизвестным): страница ждёт, пока размытие заработает, если оно нужно.
  await protectionReady();
  if (!loaded) return;
  const legacy = appearanceStore.getState().revision === 0 ? legacyAppearancePatch() : null;
  if (legacy && sync) await sync.update(legacy, true);
  dropLegacyCookies();
}

/** Перечитать настройки при возвращении на вкладку: их могли изменить на другом устройстве. */
export function refreshAppearance(): void {
  if (signedIn) void appearanceEngine().then((sync) => sync.load());
}

/** Ответ сервера, пришедший из другой вкладки через общий кеш. */
export function receiveAppearance(stored: StoredAppearance): void {
  void appearanceEngine().then((sync) => sync.receive(stored));
}

/** Гость: чужих данных на странице нет, скрывать нечего; кеш прежнего человека не применяется. */
export function settleSignedOut(): void {
  const state = appearanceStore.getState();
  if (state.status === "pending") appearanceStore.setState({ status: "signed-out" });
}

/** Выход из аккаунта: кеш внешнего вида уходит, следующий вход начнёт со скрытых чисел до ответа сервера. */
export function forgetAppearance(): void {
  signedIn = false;
  try {
    window.localStorage.removeItem(APPEARANCE_CACHE_KEY);
  } catch {
    // Хранилище недоступно (приватный режим): кеша тогда и не было.
  }
  appearanceStore.setState({ appearance: APPEARANCE_DEFAULTS, revision: 0, status: "pending" });
}

/** Кеш браузера: показанные настройки с ревизией сервера. */
export function readAppearanceCache(): StoredAppearance | null {
  try {
    return parseStoredAppearance(JSON.parse(window.localStorage.getItem(APPEARANCE_CACHE_KEY) ?? "null"));
  } catch {
    return null;
  }
}

export function writeAppearanceCache(stored: StoredAppearance): void {
  try {
    const value = JSON.stringify(stored);
    if (window.localStorage.getItem(APPEARANCE_CACHE_KEY) !== value)
      window.localStorage.setItem(APPEARANCE_CACHE_KEY, value);
  } catch {
    // Без хранилища первый кадр будет в настройках по умолчанию, затем — с сервера.
  }
}
