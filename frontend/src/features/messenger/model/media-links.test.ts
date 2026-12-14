import { describe, expect, it, vi } from "vitest";

import type { Chat } from "../domain/types";
import { refreshMediaLink } from "./media-links";
import type { MessengerState } from "./state";

vi.mock("../api/messaging-api", () => ({
  attachmentLink: vi.fn(async () => ({ url: "https://s3.test/fresh.webm", expires_at: "2026-12-14T12:00:00Z" })),
}));

function stateWith(chat: Chat): { get: () => MessengerState; set: (change: unknown) => void; chats: () => Chat[] } {
  let state = { chats: [chat] } as unknown as MessengerState;
  return {
    get: () => state,
    set: (change) => {
      const patch =
        typeof change === "function" ? (change as (s: MessengerState) => Partial<MessengerState>)(state) : change;
      state = { ...state, ...(patch as Partial<MessengerState>) };
    },
    chats: () => state.chats,
  };
}

const chat = {
  id: "chat-1",
  messages: [
    {
      id: "m-1",
      kind: "audio",
      url: "https://s3.test/old.webm",
      duration: 3,
      from: "them",
      at: 1,
      attachmentId: "a-1",
    },
    { id: "m-2", kind: "text", text: "Привет", from: "them", at: 2 },
  ],
} as unknown as Chat;

describe("a lapsed media link", () => {
  it("is replaced by a fresh one on the message", async () => {
    const store = stateWith(chat);
    const fresh = await refreshMediaLink(store.set, store.get, "chat-1", "m-1");
    expect(fresh).toBe("https://s3.test/fresh.webm");
    expect(store.chats()[0].messages[0]).toMatchObject({ url: "https://s3.test/fresh.webm" });
  });

  it("is not asked for a message without a stored file", async () => {
    const store = stateWith(chat);
    expect(await refreshMediaLink(store.set, store.get, "chat-1", "m-2")).toBeNull();
  });
});
