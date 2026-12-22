import { describe, expect, it } from "vitest";

import { followingRecording } from "./playback";
import { testMessage } from "./test-chat";

const voice = { kind: "audio", url: "https://files.test/v.m4a", duration: 3 } as const;

describe("recordings played one after another", () => {
  const messages = [
    testMessage(1, voice),
    testMessage(2, voice),
    testMessage(3),
    testMessage(4, voice),
    testMessage(5, { ...voice, from: "me" }),
  ];

  it("continue with the same person's next recording", () => {
    expect(followingRecording(messages, "m1")?.id).toBe("m2");
  });

  it("stop at a text, at another person and at the end", () => {
    expect(followingRecording(messages, "m2")).toBeNull();
    expect(followingRecording(messages, "m4")).toBeNull();
    expect(followingRecording(messages, "m5")).toBeNull();
    expect(followingRecording(messages, "gone")).toBeNull();
  });
});
