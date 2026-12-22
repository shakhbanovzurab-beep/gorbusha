import { describe, expect, it } from "vitest";

import { testMessage, testUnsent } from "../model/test-chat";
import { rowKey, timelineOf } from "./timeline";

const DAY = 86_400_000;
const NOON = new Date(2026, 5, 10, 12).getTime();

describe("the conversation's timeline", () => {
  it("groups by day and marks where the author changes", () => {
    const days = timelineOf(
      [
        testMessage(1, { at: NOON }),
        testMessage(2, { at: NOON + 1, from: "me" }),
        testMessage(3, { at: NOON + DAY, from: "me" }),
      ],
      null,
    );
    expect(days.map((day) => day.rows.map((row) => row.message.id))).toEqual([["m1", "m2"], ["m3"]]);
    expect(days.flatMap((day) => day.rows.map((row) => row.newAuthor))).toEqual([false, true, false]);
  });

  it("draws one unread line, above the first message of the other side", () => {
    const messages = [testMessage(1), testMessage(2, { from: "me" }), testMessage(3), testMessage(4)];
    const marked = timelineOf(messages, 1).flatMap((day) => day.rows.filter((row) => row.divider));
    expect(marked.map((row) => row.message.id)).toEqual(["m3"]);
    expect(timelineOf(messages, null).flatMap((day) => day.rows.filter((row) => row.divider))).toEqual([]);
  });

  it("keeps a row's key when the server accepts the message", () => {
    expect(rowKey(testUnsent("x"))).toBe(rowKey(testMessage(9, { from: "me", clientId: "x" })));
  });
});
