import { describe, expect, it } from "vitest";
import { createStore } from "zustand/vanilla";

import { APPEARANCE_DEFAULTS, type AppearancePatch, applyPatch, type StoredAppearance } from "../domain/appearance";
import { type AppearanceState, isMasked } from "./appearance-store";
import { type AppearanceTransport, createAppearanceSync } from "./appearance-sync";

type Call = { patch: AppearancePatch; resolve: (stored: StoredAppearance) => void; reject: () => void };

/** Сервер с ответами по команде теста: так видно порядок запросов и гонки. */
function fakeServer(initial: StoredAppearance = { appearance: APPEARANCE_DEFAULTS, revision: 0 }) {
  let current = initial;
  const calls: Call[] = [];
  const transport: AppearanceTransport = {
    get: () => Promise.resolve(current),
    patch: (patch) =>
      new Promise((resolve, reject) => {
        calls.push({ patch, resolve, reject });
      }),
    restoreDefaults: () => {
      current = { appearance: APPEARANCE_DEFAULTS, revision: current.revision + 1 };
      return Promise.resolve(current);
    },
  };
  /** Ответить на очередной запрос так, как ответил бы сервер. */
  const answer = async (index: number) => {
    current = { appearance: applyPatch(current.appearance, calls[index].patch), revision: current.revision + 1 };
    calls[index].resolve(current);
    await Promise.resolve();
  };
  return { transport, calls, answer, set: (stored: StoredAppearance) => (current = stored) };
}

const manualTimers = () => {
  let pending: (() => void) | null = null;
  return {
    timers: { set: (run: () => void) => (pending = run), clear: () => (pending = null) },
    fire: () => pending?.(),
  };
};

const newStore = (status: AppearanceState["status"] = "pending") =>
  createStore<AppearanceState>()(() => ({
    appearance: APPEARANCE_DEFAULTS,
    revision: 0,
    status,
    resolvedTheme: "light",
    saveFailed: false,
  }));

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("appearance sync", () => {
  it("shows a change at once and saves a burst of changes in one request", async () => {
    const store = newStore("synced");
    const server = fakeServer();
    const { timers, fire } = manualTimers();
    const sync = createAppearanceSync(store, server.transport, timers);

    for (const size of [15, 16, 17]) void sync.update({ interface_font_size: size });
    expect(store.getState().appearance.interface_font_size).toBe(17);
    expect(server.calls).toHaveLength(0);

    fire();
    await settle();
    expect(server.calls.map((call) => call.patch)).toEqual([{ interface_font_size: 17 }]);
    await server.answer(0);
    await settle();
    expect(store.getState().revision).toBe(1);
  });

  it("never lets the answer to an older request undo a newer change", async () => {
    const store = newStore("synced");
    const server = fakeServer();
    const sync = createAppearanceSync(store, server.transport);

    void sync.update({ interface_font_size: 15 }, true);
    await settle();
    void sync.update({ interface_font_size: 18, code_font_size: 11 }, true);
    await server.answer(0);
    await settle();
    // Первый ответ пришёл, второй запрос ещё в пути: на экране — последнее, что выбрал человек.
    expect(store.getState().appearance.interface_font_size).toBe(18);
    expect(store.getState().appearance.code_font_size).toBe(11);
    await server.answer(1);
    await settle();
    expect(store.getState().revision).toBe(2);
    expect(store.getState().appearance.interface_font_size).toBe(18);
  });

  it("ignores a read older than what it already shows", async () => {
    const store = newStore("synced");
    const server = fakeServer();
    const sync = createAppearanceSync(store, server.transport);
    sync.receive({ appearance: { ...APPEARANCE_DEFAULTS, streamer_mode: true }, revision: 5 });

    sync.receive({ appearance: APPEARANCE_DEFAULTS, revision: 4 });

    expect(store.getState().appearance.streamer_mode).toBe(true);
    expect(store.getState().revision).toBe(5);
  });

  it("trusts the server over the browser cache on the first read", async () => {
    const store = newStore("cached");
    store.setState({ appearance: { ...APPEARANCE_DEFAULTS, streamer_mode: false }, revision: 9 });
    const server = fakeServer({ appearance: { ...APPEARANCE_DEFAULTS, streamer_mode: true }, revision: 3 });
    const sync = createAppearanceSync(store, server.transport);

    expect(await sync.load()).toBe(true);

    expect(store.getState()).toMatchObject({ status: "synced", revision: 3 });
    expect(store.getState().appearance.streamer_mode).toBe(true);
  });

  it("goes back to the saved settings when a save fails", async () => {
    const store = newStore();
    const server = fakeServer({ appearance: APPEARANCE_DEFAULTS, revision: 2 });
    const sync = createAppearanceSync(store, server.transport);
    await sync.load();

    void sync.update({ diff_markers: "signs" }, true);
    await settle();
    server.calls[0].reject();
    await settle();

    expect(store.getState().appearance.diff_markers).toBe("color");
    expect(store.getState().saveFailed).toBe(true);
  });

  it("restores the defaults over unsent changes", async () => {
    const store = newStore();
    const server = fakeServer({ appearance: { ...APPEARANCE_DEFAULTS, code_font_size: 18 }, revision: 4 });
    const { timers } = manualTimers();
    const sync = createAppearanceSync(store, server.transport, timers);
    await sync.load();
    void sync.update({ separate_themes: true });

    await sync.restoreDefaults();

    expect(store.getState().appearance).toEqual(APPEARANCE_DEFAULTS);
    expect(store.getState().revision).toBe(5);
    expect(server.calls).toHaveLength(0);
  });

  it("keeps numbers hidden until the mode is known and when streamer mode is on", async () => {
    const store = newStore("pending");
    expect(isMasked(store.getState())).toBe(true);
    const sync = createAppearanceSync(store, fakeServer().transport);

    await sync.load();
    expect(isMasked(store.getState())).toBe(false);
    void sync.update({ streamer_mode: true }, true);
    expect(isMasked(store.getState())).toBe(true);
  });

  it("shares one request between concurrent reads", async () => {
    const store = newStore();
    const server = fakeServer();
    let reads = 0;
    const counted = {
      ...server.transport,
      get: () => {
        reads += 1;
        return server.transport.get();
      },
    };
    const sync = createAppearanceSync(store, counted);

    await Promise.all([sync.load(), sync.load(), sync.load()]);

    expect(reads).toBe(1);
  });
});
