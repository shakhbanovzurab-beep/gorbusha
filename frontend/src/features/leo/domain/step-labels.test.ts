import { describe, expect, it } from "vitest";

import { groupLabeledSteps, stageKey, stepWords } from "./step-labels";
import type { LeoStep } from "./types";

const step = (id: string, action: string, detail?: string): LeoStep => ({ id, action, detail, status: "done" });

describe("step words", () => {
  it("names category edit actions and asks for plural wording by group count", () => {
    expect(stepWords("inventory.edit_category", "create")).toEqual({
      key: "inventory.create_category",
      count: 1,
      hideDetail: true,
    });
    expect(stepWords("inventory.edit_category", "rename", 3)).toEqual({
      key: "inventory.rename_category",
      count: 3,
      hideDetail: true,
    });
    expect(stepWords("inventory.edit_category", "move")).toEqual({
      key: "inventory.move_products",
      hideDetail: true,
    });
    expect(stepWords("inventory.edit_category", undefined)).toEqual({
      key: "inventory.edit_category",
      hideDetail: true,
    });
  });

  it("keeps single and bulk category deletion apart", () => {
    expect(stepWords("inventory.delete_category", "Alpha", 2)).toEqual({
      key: "inventory.delete_category",
      count: 2,
    });
    expect(stepWords("inventory.delete_category", undefined)).toEqual({ key: "inventory.delete_categories" });
  });

  it("falls back to the toolset stage for unknown actions", () => {
    expect(stageKey("inventory.unknown")).toBe("stages.data");
    expect(stageKey("unknown.tool")).toBe("stages.other");
  });
});

describe("grouped step labels", () => {
  it("groups repeated category actions and passes the group count to the label", () => {
    const labels = (action: string, detail: string | undefined, count: number) => {
      const words = stepWords(action, detail, count);
      return `${words.key}:${words.count ?? 1}`;
    };
    const groups = groupLabeledSteps(
      [
        step("s1", "inventory.edit_category", "create"),
        step("s2", "inventory.edit_category", "create"),
        step("s3", "inventory.edit_category", "move"),
        step("s4", "inventory.delete_category", "Alpha"),
        step("s5", "inventory.delete_category", "Beta"),
      ],
      labels,
    );

    expect(groups.map((group) => [group.label, group.count, group.detail])).toEqual([
      ["inventory.create_category:2", 2, undefined],
      ["inventory.move_products:1", 1, undefined],
      ["inventory.delete_categories:1", 2, undefined],
    ]);
  });
});
