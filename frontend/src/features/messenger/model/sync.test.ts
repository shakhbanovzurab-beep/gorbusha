import { beforeEach, describe, expect, it, vi } from "vitest";

import { listChanges, listMessages, type MessageRow } from "../api/messaging-api";
import type { MessengerState } from "./state";
import { noteRevision, syncChat } from "./sync";
import { testChat, testMessage } from "./test-chat";

vi.mock("../api/messaging-api", () => ({ listChanges: vi.fn(), listMessages: vi.fn() }));

const row = (seq: number, revision = seq) =>
  ({
    id: `m${seq}`,
    client_id: `client-${seq}`,
    seq,
    revision,
    from_me: false,
    at: "2026-12-21T09:00:00Z",
    kind: "text",
    body: { text: `text ${seq}` },
    reactions: {},
    attachments: [],
  }) as unknown as MessageRow;

function store(chat = testChat({ messages: [testMessage(1)], revision: 1, latestRevision: 1 })) {
  let state = { chats: [chat] } as MessengerState;
  return {
    set: (change: Partial<MessengerState> | ((now: MessengerState) => Partial<MessengerState>)) => {
      state = { ...state, ...(typeof change === "function" ? change(state) : change) };
    },
    get: () => state,
    chat: () => state.chats[0],
  };
}

describe("catching up by revision", () => {
  beforeEach(() => vi.resetAllMocks());

  it("asks nothing when the frame is the next one", () => {
    const { set, get, chat } = store();
    noteRevision(set, get, "c", 2);
    expect([chat().revision, chat().latestRevision]).toEqual([2, 2]);
    expect(listChanges).not.toHaveBeenCalled();
  });

  it("reads what was lost between two frames, once for many frames", async () => {
    vi.mocked(listChanges).mockResolvedValue({ items: [row(2), row(3)], deleted: ["m1"], revision: 4, more: false });
    const { set, get, chat } = store();
    noteRevision(set, get, "c", 4);
    noteRevision(set, get, "c", 4);
    await syncChat(set, get, "c");
    expect(listChanges).toHaveBeenCalledOnce();
    expect(listChanges).toHaveBeenCalledWith("c", 1);
    expect(chat().messages.map((item) => item.id)).toEqual(["m2", "m3"]);
    expect(chat().revision).toBe(4);
  });

  it("follows the pages the server splits a long gap into", async () => {
    vi.mocked(listChanges)
      .mockResolvedValueOnce({ items: [row(2)], deleted: [], revision: 2, more: true })
      .mockResolvedValueOnce({ items: [row(3)], deleted: [], revision: 3, more: false });
    const { set, get, chat } = store();
    noteRevision(set, get, "c", 3);
    await syncChat(set, get, "c");
    expect(chat().messages.map((item) => item.id)).toEqual(["m1", "m2", "m3"]);
  });

  it("takes the newest page instead of a very long gap", async () => {
    let revision = 1;
    vi.mocked(listChanges).mockImplementation(async () => {
      revision += 1;
      return { items: [row(revision)], deleted: [], revision, more: true };
    });
    vi.mocked(listMessages).mockResolvedValue({ items: [row(99)], next_cursor: "98", revision: 99 });
    const { set, get, chat } = store();
    noteRevision(set, get, "c", 99);
    await syncChat(set, get, "c");
    expect(chat().messages.map((item) => item.id)).toEqual(["m99"]);
    expect([chat().hasOlder, chat().revision]).toEqual([true, 99]);
  });

  it("stays behind after a failure, so the next frame tries again", async () => {
    vi.mocked(listChanges).mockRejectedValueOnce(new TypeError("network"));
    const { set, get, chat } = store();
    noteRevision(set, get, "c", 3);
    await syncChat(set, get, "c");
    expect([chat().revision, chat().latestRevision]).toEqual([1, 3]);
    vi.mocked(listChanges).mockResolvedValue({ items: [row(3)], deleted: [], revision: 3, more: false });
    await syncChat(set, get, "c");
    expect(chat().revision).toBe(3);
  });
});
