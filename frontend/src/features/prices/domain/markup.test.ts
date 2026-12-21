import { describe, expect, it } from "vitest";

import { type Markup, NO_MARKUP, priceWithMarkup } from "./markup";

const percent = (value: number): Markup => ({ kind: "percent", value, source: "all" });

describe("the catalogue markup", () => {
  it("rounds a percentage markup up to fifty roubles", () => {
    expect(priceWithMarkup(55_900, percent(3))).toBe(57_600);
    expect(priceWithMarkup(55_500, percent(3))).toBe(57_200);
    expect(priceWithMarkup(10_010, percent(3))).toBe(10_350);
  });

  it("keeps a fixed sum and a zero markup as they are", () => {
    expect(priceWithMarkup(10_000, { kind: "fixed", value: 751, source: "all" })).toBe(10_751);
    expect(priceWithMarkup(999, NO_MARKUP)).toBe(999);
  });
});
