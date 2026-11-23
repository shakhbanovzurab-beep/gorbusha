import { describe, expect, it } from "vitest";

import type { Chat, Message } from "../domain/types";
import { markMessagesRead, mergeMessage, removeMessages, setPinned, setPresence } from "./merge";

const chat = (id: string, messages: Message[] = []): Chat => ({
  id,
  accountId: "a-2",
  name: "Поставщик",
  phone: "",
  online: false,
  unread: 0,
  pinned: false,
  blocked: false,
  messages,
});

const message = (id: string, seq: number, from: "me" | "them" = "them"): Message => ({
  id,
  clientId: id,
  seq,
  from,
  at: seq * 1_000,
  kind: "text",
  text: `m${seq}`,
  read: false,
});

describe("merging socket and optimistic messages", () => {
  it("replaces the optimistic bubble by client id", () => {
    const optimistic = { ...message("temp", 0, "me"), id: "temp" };
    const stored = { ...message("real", 1, "me"), clientId: "temp" };
    const once = mergeMessage([chat("c", [optimistic])], "c", stored, "c");
    const twice = mergeMessage(once, "c", stored, "c");

    expect(once[0].messages).toEqual([stored]);
    expect(twice[0].messages).toEqual([stored]);
  });

  it("counts unread only in a chat that is not open", () => {
    const incoming = message("m", 1);
    expect(mergeMessage([chat("c")], "c", incoming, "c")[0].unread).toBe(0);
    expect(mergeMessage([chat("c")], "c", incoming, "other")[0].unread).toBe(1);
  });

  it("keeps the sequence order and reads up to a receipt", () => {
    const merged = mergeMessage([chat("c", [message("m2", 2, "me")])], "c", message("m1", 1, "me"), "c");
    const read = markMessagesRead(merged, "c", 2);

    expect(read[0].messages.map((item) => item.seq)).toEqual([1, 2]);
    expect(read[0].messages.every((item) => item.read)).toBe(true);
  });

  it("updates presence, a pin and a deletion", () => {
    const before = chat("c", [message("m1", 1), message("m2", 2)]);
    expect(setPresence([before], "a-2", true)[0].online).toBe(true);
    expect(setPinned([before], "c", "m2")[0].pinnedMessageId).toBe("m2");
    const after = removeMessages([{ ...before, pinnedMessageId: "m2" }], "c", ["m2"]);
    expect(after[0].messages.map((item) => item.id)).toEqual(["m1"]);
    expect(after[0].pinnedMessageId).toBeNull();
  });
});
