import { describe, expect, it } from "vitest";

import { categoryAxisWidth, categoryTicks, labelled, plotHeight, tilted } from "./chart-layout";

/* Подписи графиков: категорий до 24 — подписана каждая, тесные встают наклонно; горизонтальные столбцы растут. */

const bins = Array.from({ length: 18 }, (_, index) => `${index * 50}–${(index + 1) * 50} тыс.`);

describe("chart labels", () => {
  it("shows every label of a histogram and tilts the crowded ones", () => {
    expect(categoryTicks(bins)).toEqual({ interval: 0, angle: -35, textAnchor: "end", height: 64 });
    expect(categoryTicks(["Jan", "Feb", "Mar"])).toEqual({ interval: 0, minTickGap: 0 });
    expect(categoryTicks(Array.from({ length: 40 }, (_, index) => `d${index}`))).toEqual({ minTickGap: 18 });
  });

  it("grows a horizontal bar chart with its categories and leaves room under tilted labels", () => {
    expect(plotHeight(10, 2, true, false)).toBe(428);
    expect(plotHeight(3, 1, true, false)).toBe(208);
    expect(plotHeight(200, 5, true, false)).toBe(640);
    expect(plotHeight(18, 1, false, tilted(bins))).toBe(248);
  });

  it("sizes the category axis to its longest label and labels only a few unstacked bars", () => {
    expect(categoryAxisWidth(["vr", "smart_home"])).toBe(77);
    expect(categoryAxisWidth(["x".repeat(80)])).toBe(180);
    expect([labelled(20, false), labelled(30, false), labelled(5, true)]).toEqual([true, false, false]);
  });
});
