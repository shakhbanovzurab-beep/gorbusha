import { describe, expect, it } from "vitest";

import { highlightPattern } from "./highlight";
import { matchesSearch, searchScore } from "./match";

describe("platform search", () => {
  it("finds Latin names by Russian spelling and Russian names by Latin spelling", () => {
    expect(matchesSearch("айпад", ["iPad"])).toBe(true);
    expect(matchesSearch("айпад", ["Apple iPad Pro 11"])).toBe(true);
    expect(matchesSearch("айпад", ["iPad Air 11"])).toBe(true);
    expect(matchesSearch("iPad", ["Айпад Про"])).toBe(true);
    expect(matchesSearch("айпад", ["Samsung Galaxy"])).toBe(false);
  });

  it("matches partial words and words inside longer names", () => {
    expect(matchesSearch("iPad", ["iPad Pro"])).toBe(true);
    expect(matchesSearch("Pad", ["iPad"])).toBe(true);
    expect(matchesSearch("про ipad", ["Apple iPad Pro"])).toBe(true);
    expect(matchesSearch("айпад про", ["Apple iPad Pro"])).toBe(true);
  });

  it("understands brand aliases, inflections and small typos", () => {
    expect(matchesSearch("самсунг", ["Samsung Galaxy S26"])).toBe(true);
    expect(matchesSearch("самсунгами", ["Samsung Galaxy S26"])).toBe(true);
    expect(matchesSearch("samsng", ["Samsung Galaxy S26"])).toBe(true);
    expect(matchesSearch("макбук", ["MacBook Air 13"])).toBe(true);
  });

  it("finds rare catalog names by their Russian pronunciation and category", () => {
    const whoop = ["Whoop MG SuperKnit Luxe Obsidian Life", "Whoop", "wearables"];
    expect(matchesSearch("вуп", whoop)).toBe(true);
    expect(matchesSearch("вуп люкс", whoop)).toBe(true);
    expect(matchesSearch("вейфарер", ["Wayfarer (Gen 3) G15 Green Havana", "Meta", "glasses"])).toBe(true);
    expect(matchesSearch("очки", ["Wayfarer (Gen 3) G15 Green Havana", "Meta", "glasses"])).toBe(true);
    expect(matchesSearch("планшет", ["Xiaomi Pad 8 Pro", "Xiaomi", "tablets"])).toBe(true);
    expect(matchesSearch("наушники", ["Galaxy Buds 4 Pro", "Samsung", "audio"])).toBe(true);
  });

  it("ranks exact, prefix and substring matches in order", () => {
    const exact = searchScore("айпад", ["iPad"]);
    const prefix = searchScore("айпад", ["iPad Pro"]);
    const inside = searchScore("айпад", ["Чехол для iPad"]);
    const subtitle = searchScore("айпад", ["Чехол", "для iPad"], [12, 5]);
    expect(exact).toBeGreaterThan(prefix);
    expect(prefix).toBeGreaterThan(inside);
    expect(inside).toBeGreaterThan(subtitle);
  });

  it("highlights matches in both alphabets", () => {
    const pattern = highlightPattern("айпад");
    expect(pattern).not.toBeNull();
    expect("iPad Pro".split(pattern as RegExp)).toEqual(["", "iPad", " Pro"]);
  });
});
