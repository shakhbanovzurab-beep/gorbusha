import { describe, expect, it } from "vitest";

import { commonCategory, isCorrected, placeReason, type ShelfModel } from "./supply-shelf";

const model: ShelfModel = {
  subject: "model:phone|iphone|18|pro",
  name: "iPhone 18 Pro",
  goods: 4,
  categories: ["Смартфоны"],
  origin: "tree",
  doubt: null,
  line: "line:phone|apple",
  lineGoods: 12,
  rule: null,
  unplaced: false,
};

describe("категории трансляции", () => {
  it("объясняет, кто выбрал категорию", () => {
    expect(placeReason(model)).toBe("Смартфоны · по вашим категориям");
    expect(placeReason({ ...model, origin: "model" })).toBe("Смартфоны · подобрал Leo");
    expect(placeReason({ ...model, categories: [""], origin: "store" })).toBe("Без категории · выбрали вы");
  });

  it("различает «нет подходящей» и «подходят несколько»", () => {
    const unplaced = { ...model, categories: [""], unplaced: true };
    expect(placeReason({ ...unplaced, doubt: "nothing" })).toBe("Подходящей категории нет");
    expect(placeReason({ ...unplaced, doubt: "several" })).toBe("Подходят несколько категорий");
  });

  it("не выдаёт одну категорию за общую, когда варианты стоят в разных", () => {
    expect(commonCategory(model)).toBe("Смартфоны");
    expect(commonCategory({ ...model, categories: ["Смартфоны", "Витрина"] })).toBe("");
  });

  it("снять можно только правку магазина", () => {
    expect((["tree", "model", "rule", "store"] as const).map((origin) => isCorrected({ ...model, origin }))).toEqual([
      false,
      false,
      true,
      true,
    ]);
  });
});
