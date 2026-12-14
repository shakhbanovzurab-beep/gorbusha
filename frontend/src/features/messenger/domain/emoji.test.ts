import { describe, expect, it } from "vitest";

import { emojiCount, emojiScale } from "./emoji";

describe("emoji-only messages", () => {
  it("draws one emoji large, two or three medium and four as text", () => {
    expect(emojiScale("😀")).toBe("large");
    expect(emojiScale("😀😂")).toBe("medium");
    expect(emojiScale("😀 😂 👍")).toBe("medium");
    expect(emojiScale("😀😂👍🔥")).toBeNull();
  });

  it("counts a composed emoji as one", () => {
    expect(emojiCount("👨‍👩‍👧‍👦")).toBe(1);
    expect(emojiCount("👍🏽")).toBe(1);
    expect(emojiCount("🇷🇺")).toBe(1);
    expect(emojiCount("1️⃣")).toBe(1);
    expect(emojiCount("❤️")).toBe(1);
  });

  it("treats any letter, digit or punctuation as text", () => {
    expect(emojiScale("ок 👍")).toBeNull();
    expect(emojiScale("1")).toBeNull();
    expect(emojiScale("!")).toBeNull();
    expect(emojiScale("")).toBeNull();
    expect(emojiScale("   ")).toBeNull();
  });
});
