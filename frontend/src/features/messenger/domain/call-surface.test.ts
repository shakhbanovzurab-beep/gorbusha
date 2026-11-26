import { describe, expect, it } from "vitest";

import { inMessenger } from "./call-surface";

describe("inMessenger", () => {
  it("is true on the supplier and store messenger pages", () => {
    expect(inMessenger("/app/messages")).toBe(true);
    expect(inMessenger("/store/messages")).toBe(true);
  });

  it("is false on every other cabinet page", () => {
    expect(inMessenger("/app/dashboard")).toBe(false);
    expect(inMessenger("/app/inbox")).toBe(false);
    expect(inMessenger("/store/orders")).toBe(false);
    expect(inMessenger("/app/messages-old")).toBe(false);
  });
});
