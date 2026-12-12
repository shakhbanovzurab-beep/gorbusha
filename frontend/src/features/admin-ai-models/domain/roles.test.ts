import { describe, expect, it } from "vitest";

import { defaultOf } from "./roles";

describe("defaultOf", () => {
  it("finds the role's default and nothing for a role without one", () => {
    const defaults = [{ role: "leo" as const, model_id: "a", fallback_model_id: "b", temperature: null }];

    expect(defaultOf(defaults, "leo")?.fallback_model_id).toBe("b");
    expect(defaultOf(defaults, "transcript")).toBeUndefined();
  });
});
