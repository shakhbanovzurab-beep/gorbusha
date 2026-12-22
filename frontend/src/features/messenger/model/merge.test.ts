import { describe, expect, it } from "vitest";

import type { Chat } from "../domain/types";
import { putMessages, removeMessages, withDetails, withHistory, withOlder } from "./merge";
import { testChat, testMessage, testUnsent } from "./test-chat";

const ids = (chat: Chat) => chat.messages.map((item) => item.id);

describe("putting messages into a chat", () => {
  it("replaces the optimistic bubble once, whatever comes first: the answer or the echo", () => {
    const stored = testMessage(1, { from: "me", clientId: "temp" });
    const once = putMessages(testChat({ messages: [testUnsent("temp")] }), [stored]);
    expect(once.messages).toEqual([stored]);
    expect(putMessages(once, [stored]).messages).toEqual([stored]);
  });

  it("does not let a foreign client id take over an unsent message", () => {
    const chat = putMessages(testChat({ messages: [testUnsent("same")] }), [testMessage(1, { clientId: "same" })]);
    expect(ids(chat)).toEqual(["m1", "same"]);
  });

  it("orders by number and keeps unsent messages at the end", () => {
    const chat = putMessages(testChat({ messages: [testUnsent("temp", 1)] }), [testMessage(3), testMessage(2)]);
    expect(ids(chat)).toEqual(["m2", "m3", "temp"]);
    expect(chat.lastMessage?.id).toBe("temp");
  });

  it("ignores a copy older than the one on screen", () => {
    const edited = testMessage(1, { revision: 9, editedAt: 5 });
    const chat = putMessages(testChat({ messages: [edited] }), [testMessage(1, { revision: 4 })]);
    expect(chat.messages[0]).toBe(edited);
  });

  it("does not leave a hole: a message above the loaded piece is not added", () => {
    const chat = putMessages(testChat({ messages: [testMessage(50)], hasOlder: true }), [testMessage(3)]);
    expect(ids(chat)).toEqual(["m50"]);
  });

  it("keeps the shown file link when the server signs a new one", () => {
    const image = { kind: "image", url: "https://files.test/old", name: "a.png" } as const;
    const chat = putMessages(testChat({ messages: [testMessage(1, image)] }), [
      testMessage(1, { ...image, url: "https://files.test/new", revision: 2 }),
    ]);
    expect(chat.messages[0]).toMatchObject({ url: "https://files.test/old", revision: 2 });
  });

  it("only updates the preview while the history is not loaded", () => {
    const chat = putMessages(testChat({ loaded: false, lastMessage: testMessage(4) }), [testMessage(5)]);
    expect([ids(chat), chat.lastMessage?.id]).toEqual([[], "m5"]);
  });
});

describe("history pages", () => {
  it("replaces the loaded piece and keeps what is not sent", () => {
    const before = testChat({ messages: [testMessage(1), testUnsent("temp")], latestRevision: 3 });
    const chat = withHistory(before, { messages: [testMessage(8), testMessage(9)], hasOlder: true, revision: 12 });
    expect(ids(chat)).toEqual(["m8", "m9", "temp"]);
    expect([chat.revision, chat.latestRevision, chat.hasOlder]).toEqual([12, 12, true]);
  });

  it("adds the page above once", () => {
    const before = testChat({ messages: [testMessage(3)], hasOlder: true });
    const chat = withOlder(withOlder(before, [testMessage(1), testMessage(2)], false), [testMessage(1)], false);
    expect(ids(chat)).toEqual(["m1", "m2", "m3"]);
    expect(chat.hasOlder).toBe(false);
  });
});

describe("removing messages", () => {
  it("drops them from the history, the pins and the preview", () => {
    const pinned = testMessage(2);
    const before = testChat({
      messages: [testMessage(1), pinned],
      lastMessage: pinned,
      pinnedMessageIds: ["m1", "m2"],
      pinnedMessages: [testMessage(1), pinned],
    });
    const chat = removeMessages(before, ["m2"]);
    expect([ids(chat), chat.pinnedMessageIds, chat.lastMessage?.id]).toEqual([["m1"], ["m1"], "m1"]);
    expect(chat.pinnedMessages.map((item) => item.id)).toEqual(["m1"]);
  });

  it("returns the same chat when there is nothing to remove", () => {
    const chat = testChat({ messages: [testMessage(1)] });
    expect(removeMessages(chat, ["other"])).toBe(chat);
  });
});

describe("fresh details of a known chat", () => {
  it("never moves a receipt back", () => {
    const known = testChat({ readSeq: 7, peerReadSeq: 6, peerDeliveredSeq: 6, lastMessage: testMessage(7) });
    const chat = withDetails(known, testChat({ readSeq: 5, unread: 2, peerReadSeq: 4, lastMessage: testMessage(7) }));
    expect([chat.readSeq, chat.unread, chat.peerReadSeq, chat.peerDeliveredSeq]).toEqual([7, 0, 6, 6]);
  });

  it("keeps the loaded history and its revision", () => {
    const known = testChat({ messages: [testMessage(1)], revision: 1, latestRevision: 1 });
    const chat = withDetails(known, testChat({ loaded: false, revision: 0, latestRevision: 5 }));
    expect([ids(chat), chat.loaded, chat.revision, chat.latestRevision]).toEqual([["m1"], true, 1, 5]);
  });
});
