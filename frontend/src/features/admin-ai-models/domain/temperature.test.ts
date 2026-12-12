import { describe, expect, it } from "vitest";

import { parseTemperature } from "./temperature";

describe("parseTemperature", () => {
  it("reads an empty field as the built-in temperature", () => {
    expect(parseTemperature("  ")).toEqual({ kind: "built-in" });
  });

  it("reads numbers within 0 to 2, with a comma or a dot", () => {
    expect(parseTemperature("0")).toEqual({ kind: "value", value: 0 });
    expect(parseTemperature("0,35")).toEqual({ kind: "value", value: 0.35 });
    expect(parseTemperature("2")).toEqual({ kind: "value", value: 2 });
  });

  it("refuses what the server would refuse", () => {
    expect(parseTemperature("2.5")).toEqual({ kind: "invalid" });
    expect(parseTemperature("-0.1")).toEqual({ kind: "invalid" });
    expect(parseTemperature("warm")).toEqual({ kind: "invalid" });
  });
});
