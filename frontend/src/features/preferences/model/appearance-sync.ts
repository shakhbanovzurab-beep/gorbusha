import type { StoreApi } from "zustand/vanilla";

import {
  APPEARANCE_DEFAULTS,
  type AppearancePatch,
  applyPatch,
  mergePatches,
  type StoredAppearance,
} from "../domain/appearance";
import type { AppearanceState } from "./appearance-store";

/** Транспорт настроек: в работе — API identity, в тестах — подделка с управляемыми ответами. */
export type AppearanceTransport = {
  get: () => Promise<StoredAppearance>;
  patch: (patch: AppearancePatch) => Promise<StoredAppearance>;
  restoreDefaults: () => Promise<StoredAppearance>;
};

type Timers = { set: (run: () => void, ms: number) => unknown; clear: (handle: unknown) => void };

const SAVE_DELAY_MS = 400;

/**
 * Синхронизация внешнего вида с сервером. Изменение видно сразу (оптимистично), а уходит на сервер с паузой:
 * десять щелчков по стрелке размера — один запрос. Запросы идут строго по одному, ответ со старшей ревизией
 * заменяет показанное, а несохранённые изменения этой вкладки накладываются поверх — так ни ответ на старый
 * запрос, ни чтение другой вкладки не откатывают то, что человек только что выбрал. Сбой сохранения
 * возвращает последнее сохранённое на сервере и поднимает `saveFailed`.
 */
export function createAppearanceSync(
  store: StoreApi<AppearanceState>,
  transport: AppearanceTransport,
  timers: Timers = { set: (run, ms) => setTimeout(run, ms), clear: (handle) => clearTimeout(handle as number) },
) {
  let saved: StoredAppearance | null = null;
  let unsent: AppearancePatch | null = null;
  let sending: AppearancePatch | null = null;
  let queue: Promise<void> = Promise.resolve();
  let timer: unknown = null;
  let loading: Promise<boolean> | null = null;

  /** Сохранённое на сервере и поверх — ещё не подтверждённые изменения этой вкладки. */
  function shown(base: StoredAppearance) {
    let appearance = base.appearance;
    if (sending) appearance = applyPatch(appearance, sending);
    if (unsent) appearance = applyPatch(appearance, unsent);
    return appearance;
  }

  /** Принимает настройки сервера, если они не старше уже принятых; `first` — первое чтение сессии. */
  function accept(stored: StoredAppearance, first = false): boolean {
    const state = store.getState();
    if (!first && state.status === "synced" && stored.revision < state.revision) return false;
    saved = stored;
    store.setState({ appearance: shown(stored), revision: stored.revision, status: "synced" });
    return true;
  }

  function enqueue(work: () => Promise<void>): Promise<void> {
    queue = queue.then(work, work);
    return queue;
  }

  function failed() {
    store.setState({ saveFailed: true });
    if (saved) store.setState({ appearance: shown(saved) });
  }

  function flush(): Promise<void> {
    if (timer !== null) timers.clear(timer);
    timer = null;
    return enqueue(async () => {
      if (!unsent) return;
      sending = unsent;
      unsent = null;
      try {
        const answer = await transport.patch(sending);
        sending = null;
        accept(answer);
        store.setState({ saveFailed: false });
      } catch {
        sending = null;
        failed();
      }
    });
  }

  return {
    /** Изменить настройки: видно сразу, сохраняется с паузой; `now` — без паузы (режим стримера). */
    update(patch: AppearancePatch, now = false): Promise<void> {
      unsent = unsent ? mergePatches(unsent, patch) : patch;
      store.setState((state) => ({ appearance: applyPatch(state.appearance, patch) }));
      if (now) return flush();
      if (timer !== null) timers.clear(timer);
      timer = timers.set(() => void flush(), SAVE_DELAY_MS);
      return Promise.resolve();
    },

    /** Все настройки по умолчанию: несохранённые изменения отменяются, сервер поднимает ревизию. */
    restoreDefaults(): Promise<void> {
      if (timer !== null) timers.clear(timer);
      timer = null;
      unsent = null;
      store.setState({ appearance: APPEARANCE_DEFAULTS });
      return enqueue(async () => {
        try {
          accept(await transport.restoreDefaults());
          store.setState({ saveFailed: false });
        } catch {
          failed();
        }
      });
    },

    /** Прочитать настройки с сервера; одновременные вызовы делят один запрос. Истина — если прочитаны. */
    load(): Promise<boolean> {
      loading ??= transport
        .get()
        .then((stored) => accept(stored, store.getState().status !== "synced"))
        .then(() => true)
        .catch(() => false)
        .finally(() => {
          loading = null;
        });
      return loading;
    },

    /** Настройки из другой вкладки (через кеш): только не старше уже принятых. */
    receive(stored: StoredAppearance) {
      if (stored.revision >= store.getState().revision) accept(stored);
    },

    /** Отправить отложенное сейчас: перед уходом со страницы. */
    flush,
  };
}

export type AppearanceSync = ReturnType<typeof createAppearanceSync>;
