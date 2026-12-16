import { describe, expect, it } from "vitest";

import { canNestCategory, categoryOptions, categoryTree, subtreeIds } from "./category-tree";

const nodes = [
  { id: "phones", name: "Смартфоны", parentId: null },
  { id: "apple", name: "Apple", parentId: "phones" },
  { id: "iphone", name: "iPhone", parentId: "apple" },
  { id: "cases", name: "Чехлы", parentId: "phones" },
  { id: "accessories", name: "Аксессуары", parentId: null },
  { id: "orphan", name: "Сирота", parentId: "missing" },
];

describe("category tree", () => {
  it("orders parents before children with depth and orphan roots", () => {
    const rows = categoryTree(nodes);

    expect(rows.map(({ category, depth }) => [category.name, depth])).toEqual([
      ["Аксессуары", 0],
      ["Сирота", 0],
      ["Смартфоны", 0],
      ["Apple", 1],
      ["iPhone", 2],
      ["Чехлы", 1],
    ]);
    expect(rows.find((row) => row.category.id === "phones")?.hasChildren).toBe(true);
    expect(rows.find((row) => row.category.id === "iphone")?.hasChildren).toBe(false);
  });

  it("builds full path labels and guards cycles", () => {
    const options = categoryOptions(nodes);
    expect(options.find((item) => item.name === "iPhone")?.label).toBe("Смартфоны / Apple / iPhone");
    const loop = [
      { id: "a", name: "A", parentId: "b" },
      { id: "b", name: "B", parentId: "a" },
    ];
    expect(
      categoryTree(loop)
        .map((row) => row.category.id)
        .sort(),
    ).toEqual(["a", "b"]);
  });

  it("collects subtrees and refuses nesting into itself or its children", () => {
    expect([...subtreeIds(nodes, "phones")].sort()).toEqual(["apple", "cases", "iphone", "phones"]);
    expect(canNestCategory(nodes, "apple", "phones")).toBe(true);
    expect(canNestCategory(nodes, "apple", "apple")).toBe(false);
    expect(canNestCategory(nodes, "phones", "iphone")).toBe(false);
    expect(canNestCategory(nodes, "cases", "apple")).toBe(true);
    expect(canNestCategory(nodes, "apple", null)).toBe(true);
  });
});
