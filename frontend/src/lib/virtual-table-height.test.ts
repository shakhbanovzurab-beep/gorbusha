import { describe, expect, it } from "vitest";

import { measuredRowHeight } from "./virtual-table-height";

describe("measuredRowHeight", () => {
  it("keeps the real height of a laid-out row", () => {
    expect(measuredRowHeight(58, 64)).toBe(58);
  });

  it("falls back to the estimate for a hidden row measured as zero", () => {
    expect(measuredRowHeight(0, 64)).toBe(64);
    expect(measuredRowHeight(Number.NaN, 64)).toBe(64);
  });
});
