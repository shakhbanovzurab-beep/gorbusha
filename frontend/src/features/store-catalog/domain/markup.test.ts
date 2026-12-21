import { describe, expect, it } from "vitest";

import { markupAmount, NO_MARKUP, priceWithMarkup } from "./markup";

describe("the store markup", () => {
  it("rounds a percentage markup up to fifty roubles and adds a fixed sum", () => {
    expect(priceWithMarkup(10_000, { kind: "percent", value: 12.5 })).toBe(11_250);
    expect(priceWithMarkup(55_900, { kind: "percent", value: 3 })).toBe(57_600);
    expect(priceWithMarkup(55_500, { kind: "percent", value: 3 })).toBe(57_200);
    expect(priceWithMarkup(10_010, { kind: "percent", value: 3 })).toBe(10_350);
    expect(priceWithMarkup(10_000, { kind: "fixed", value: 751 })).toBe(10_751);
    expect(markupAmount(10_000, { kind: "percent", value: 10 })).toBe(1_000);
  });

  it("leaves a price unchanged without a markup", () => {
    expect(priceWithMarkup(999, NO_MARKUP)).toBe(999);
  });
});
