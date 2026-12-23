import { describe, expect, it } from "vitest";

import { FILTER_STATUSES, filterCount, ORDER_FILTERS } from "./order-filters";

describe("incoming order tabs", () => {
  const counts = { sent: 1, processing: 2, packed: 4, shipped: 8, delivered: 16, cancelled: 32 };

  it("puts every status on exactly one tab", () => {
    expect(Object.values(FILTER_STATUSES).flat().toSorted()).toEqual(Object.keys(counts).toSorted());
  });

  it("counts the whole history, not the loaded rows", () => {
    const numbers = ORDER_FILTERS.map(({ key }) => [key, filterCount(counts, key)]);
    expect(Object.fromEntries(numbers)).toEqual({ all: 63, new: 1, active: 6, shipped: 8, done: 48 });
  });
});
