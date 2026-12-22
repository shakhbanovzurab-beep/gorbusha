import { describe, expect, it } from "vitest";

import { holdMove } from "./use-hold-to-record";

describe("where the finger goes while recording", () => {
  it("cancels to the left, locks upwards, otherwise keeps holding", () => {
    expect(holdMove(0, 0)).toBe("hold");
    expect(holdMove(60, 40)).toBe("hold");
    expect(holdMove(100, 10)).toBe("cancel");
    expect(holdMove(10, 80)).toBe("lock");
    expect(holdMove(100, 120)).toBe("lock");
  });
});
