import { describe, expect, it } from "vitest";

import type { StoreProduct } from "./product";
import { MARKUP_ACTION, STOCK_ACTION } from "./value-action";

const product = (changes: Partial<StoreProduct>) => ({ stock: 11, supply: null, ...changes }) as StoreProduct;

describe("value actions of one product", () => {
  it("offers only the store's own units when a supplier's stock is on top of them", () => {
    const supplied = product({ supply: { ownUnits: 1 } as StoreProduct["supply"] });
    expect(STOCK_ACTION.initial(supplied)).toBe("1");
    expect(STOCK_ACTION.hint(supplied)).toContain("только ваши единицы");
    expect(STOCK_ACTION.initial(product({}))).toBe("11");
  });

  it("writes whole units and an untouched markup, each to its own field", () => {
    expect(STOCK_ACTION.edit(3.9)).toEqual({ stock: 3 });
    expect(MARKUP_ACTION.edit(12.5)).toEqual({ markupPercent: 12.5 });
    expect(MARKUP_ACTION.max).toBe(10_000);
  });
});
