import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Scene } from "../domain/contract";
import { WhiteboardSession } from "./session";

vi.mock("@/features/identity/model/session", () => ({ accessToken: () => "token-1" }));

const scenes = vi.hoisted(() => ({ resolve: (_scene: Scene) => undefined as void }));
vi.mock("../api/whiteboards-api", () => ({
  whiteboardsApi: {
    scene: () =>
      new Promise<Scene>((resolve) => {
        scenes.resolve = resolve;
      }),
    save: vi.fn(),
  },
}));

/** Сокет-двойник: считает открытые соединения. */
class FakeSocket {
  static readonly OPEN = 1;
  static opened: FakeSocket[] = [];
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;

  constructor(readonly url: string) {
    FakeSocket.opened.push(this);
  }

  send() {
    // Отправленное сцене эти проверки не читают.
  }

  close() {
    this.readyState = 3;
  }
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 0));

const scene: Scene = { elements: [], files: {}, version: 1, updated_at: null };

describe("the whiteboard session", () => {
  beforeEach(() => {
    FakeSocket.opened = [];
    vi.stubGlobal("WebSocket", FakeSocket);
    vi.stubGlobal("window", { location: { protocol: "https:", host: "gorbusha.tech" }, clearTimeout, setTimeout });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("opens the live socket once the scene is loaded", async () => {
    const session = new WhiteboardSession("board-1", "account-1");
    const started = session.start();
    scenes.resolve(scene);
    await started;
    expect(FakeSocket.opened.map((socket) => socket.url)).toEqual(["wss://gorbusha.tech/v1/whiteboards/board-1/live"]);
  });

  it("opens no socket when the board is left before its scene arrives", async () => {
    const session = new WhiteboardSession("board-1", "account-1");
    const started = session.start();
    session.close();
    scenes.resolve(scene);
    await started;
    await settled();
    expect(FakeSocket.opened).toEqual([]);
  });
});
