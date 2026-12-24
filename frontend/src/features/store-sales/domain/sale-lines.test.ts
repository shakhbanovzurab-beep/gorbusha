import { describe, expect, it } from "vitest";

import type { SaleItem } from "./sale";
import { addProduct, draftOf, linesBody, linesChanged, linesTotal, removeLine, setLineQuantity } from "./sale-lines";

const ITEMS: SaleItem[] = [
  { id: "l1", sku: "A-1", name: "iPad", quantity: 5, price: 42_850, cost: 40_000 },
  { id: "l2", sku: "", name: "Доставка", quantity: 1, price: 500, cost: 0 },
];
const CASE = { sku: "B-2", name: "Чехол", price: 1_000 };

describe("sale lines draft", () => {
  it("is unchanged until a quantity, a line or a product differs", () => {
    const lines = draftOf(ITEMS);
    expect(linesChanged(ITEMS, lines)).toBe(false);
    expect(linesChanged(ITEMS, setLineQuantity(lines, "l1", 4))).toBe(true);
    expect(linesChanged(ITEMS, removeLine(lines, "l2"))).toBe(true);
    expect(linesChanged(ITEMS, addProduct(removeLine(lines, "l2"), CASE))).toBe(true);
  });

  it("adds one more unit of a product the sale already has, whatever the case of its SKU", () => {
    const lines = addProduct(draftOf(ITEMS), { sku: " a-1 ", name: "iPad", price: 43_000 });
    expect(lines).toHaveLength(2);
    expect(lines[0]).toMatchObject({ id: "l1", quantity: 6, price: 42_850 });
  });

  it("counts the total and splits the request into kept and added lines", () => {
    const lines = addProduct(setLineQuantity(draftOf(ITEMS), "l1", 2), CASE);
    expect(linesTotal(lines)).toBe(87_200);
    expect(linesBody(lines)).toEqual({
      items: [
        { id: "l1", quantity: 2 },
        { id: "l2", quantity: 1 },
      ],
      added: [{ sku: "B-2", name: "Чехол", quantity: 1 }],
    });
  });
});
