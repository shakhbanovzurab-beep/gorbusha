import { describe, expect, it } from "vitest";

import { messageStatus } from "../domain/message-status";
import { received } from "./incoming";
import { readUpTo } from "./reading";
import { testChat, testMessage, testUnsent } from "./test-chat";

describe("an incoming message", () => {
  it("counts once, however many times the frame arrives", () => {
    const once = received(testChat({ messages: [testMessage(1)], readSeq: 1 }), testMessage(2));
    expect(once.unread).toBe(1);
    expect(received(once, testMessage(2, { revision: 5 })).unread).toBe(1);
  });

  it("does not count own messages and what is already read elsewhere", () => {
    expect(received(testChat(), testMessage(2, { from: "me" })).unread).toBe(0);
    expect(received(testChat({ readSeq: 4 }), testMessage(3)).unread).toBe(0);
  });
});

describe("read receipts", () => {
  it("leave what came after the receipt unread", () => {
    const chat = testChat({ messages: [testMessage(1), testMessage(2), testMessage(3)], unread: 3 });
    expect(readUpTo([chat], "c", 2)[0]).toMatchObject({ readSeq: 2, unread: 1 });
    expect(readUpTo([{ ...chat, readSeq: 3 }], "c", 2)[0].readSeq).toBe(3);
  });

  it("give every own message its ticks", () => {
    const receipts = { peerReadSeq: 1, peerDeliveredSeq: 2 };
    const status = [1, 2, 3].map((seq) => messageStatus(testMessage(seq, { from: "me" }), receipts));
    expect(status).toEqual(["read", "delivered", "sent"]);
    expect(messageStatus(testUnsent("temp"), receipts)).toBe("sending");
    expect(messageStatus({ ...testUnsent("temp"), failed: true }, receipts)).toBe("failed");
    expect(messageStatus(testMessage(1), receipts)).toBeNull();
  });
});
