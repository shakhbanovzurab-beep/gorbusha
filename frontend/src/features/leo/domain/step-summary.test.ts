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

  it("does not merge identical labels with different details", () => {
    const groups = groupSteps(
      [step("s1", "notes.search", "budget"), step("s2", "notes.search", "travel")],
      () => "Searching",
    );

    expect(groups).toHaveLength(2);
  });
});
