import { describe, expect, it } from "vitest";

import { findArchitectureProblems } from "./architecture/check";

// Правила структуры кабинета — часть npm test, а не отдельная команда.
describe("architecture", () => {
  it("keeps the slice rules, the 200-line limit, no cycles, no barrel files and no unused code", () => {
    expect(findArchitectureProblems()).toEqual([]);
  });
});
