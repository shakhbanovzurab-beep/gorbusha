import { describe, expect, it } from "vitest";

import { isAnswered, NO_ANSWER, withChoice, withText } from "./clarification";

const many = { allow_multiple: true };
const one = { allow_multiple: false };

describe("an answer to Leo's question", () => {
  it("collects several options, drops one pressed again and keeps the person's own words", () => {
    const both = withChoice(many, withChoice(many, NO_ANSWER, "A"), "B");
    const worded = withText(many, both, "and C");

    expect(both.choices).toEqual(["A", "B"]);
    expect(worded).toEqual({ choices: ["A", "B"], text: "and C" });
    expect(withChoice(many, worded, "A")).toEqual({ choices: ["B"], text: "and C" });
  });

  it("holds one option or the person's own words when only one answer fits", () => {
    const picked = withChoice(one, withChoice(one, NO_ANSWER, "A"), "B");
    const worded = withText(one, picked, "C");

    expect(picked).toEqual({ choices: ["B"], text: "" });
    expect(worded).toEqual({ choices: [], text: "C" });
    expect(withChoice(one, worded, "A")).toEqual({ choices: ["A"], text: "" });
  });

  it("is ready to send once something is chosen or written", () => {
    expect(isAnswered(NO_ANSWER)).toBe(false);
    expect(isAnswered({ choices: [], text: "  " })).toBe(false);
    expect(isAnswered({ choices: ["A"], text: "" })).toBe(true);
    expect(isAnswered({ choices: [], text: "C" })).toBe(true);
  });
});
