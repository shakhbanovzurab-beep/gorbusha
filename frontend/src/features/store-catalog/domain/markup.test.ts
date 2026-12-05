import { describe, expect, it } from "vitest";

import { markupAmount, NO_MARKUP, priceWithMarkup } from "./markup";

describe("the store markup", () => {
  it("adds a share or a fixed sum in whole roubles", () => {
    expect(priceWithMarkup(10_000, { kind: "percent", value: 12.5 })).toBe(11_250);
    expect(priceWithMarkup(10_000, { kind: "fixed", value: 750 })).toBe(10_750);
    expect(markupAmount(10_000, { kind: "percent", value: 10 })).toBe(1_000);
  });

  it("leaves a price unchanged without a markup", () => {
    expect(priceWithMarkup(999, NO_MARKUP)).toBe(999);
  });
});
