import { describe, expect, it } from "vitest";

import { beforeSignOut, runBeforeSignOut } from "./before-sign-out";

describe("before-sign-out cleanup", () => {
  it("runs every registered action and survives failures", async () => {
    const calls: string[] = [];
    const remove = beforeSignOut(async () => {
      calls.push("first");
      throw new Error("network");
    });
    const second = beforeSignOut(() => {
      calls.push("second");
    });
    await runBeforeSignOut();
    remove();
    second();
    await runBeforeSignOut();
    expect(calls).toEqual(["first", "second"]);
  });
});
