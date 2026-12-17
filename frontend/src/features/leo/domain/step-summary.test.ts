import { describe, expect, it } from "vitest";

import { groupSteps } from "./step-summary";
import type { LeoStep } from "./types";

const step = (id: string, action: string, detail?: string): LeoStep => ({
  id,
  action,
  detail,
  status: "done",
});

describe("step grouping", () => {
  it("groups identical consecutive actions but keeps different tools apart", () => {
    const groups = groupSteps(
      [step("s1", "inventory.categories"), step("s2", "inventory.products"), step("s3", "inventory.products")],
      (item) => item.action,
    );

    expect(groups.map(({ action, count }) => [action, count])).toEqual([
      ["inventory.categories", 1],
      ["inventory.products", 2],
    ]);
  });

  it("merges identical visible labels across different tools and drops a differing detail", () => {
    const groups = groupSteps(
      [step("s1", "notes.search", "budget"), step("s2", "notes.find", "travel")],
      () => "Searching",
    );

    expect(groups).toEqual([
      {
        key: "s1",
        action: "notes.search",
        label: "Searching",
        detail: undefined,
        status: "done",
        durationMs: 0,
        count: 2,
      },
    ]);
  });

  it("keeps identical labels apart when another visible step sits between them", () => {
    const groups = groupSteps(
      [step("s1", "catalog.search_products"), step("s2", "orders.list"), step("s3", "catalog.query")],
      (item) => (item.action.startsWith("catalog.") ? "Смотрю каталог" : "Смотрю заказы"),
    );

    expect(groups.map(({ label, count }) => [label, count])).toEqual([
      ["Смотрю каталог", 1],
      ["Смотрю заказы", 1],
      ["Смотрю каталог", 1],
    ]);
  });

  it("ignores hidden technical steps when grouping and sums their group's duration", () => {
    const groups = groupSteps(
      [
        { ...step("s1", "catalog.search_products"), durationMs: 200 },
        step("hidden", "core.load_toolset"),
        { ...step("s2", "catalog.query"), durationMs: 300, status: "running" },
      ],
      () => "Смотрю каталог",
    );

    expect(groups).toHaveLength(1);
    expect(groups[0]).toMatchObject({ count: 2, durationMs: 500, status: "running" });
  });
});
