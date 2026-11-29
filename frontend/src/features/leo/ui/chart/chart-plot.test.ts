import { createElement } from "react";

import { renderToStaticMarkup } from "react-dom/server";
import { IntlProvider } from "use-intl";
import { describe, expect, it } from "vitest";

import type { ChartSpec, ChartType } from "../../domain/artifacts";
import { boxStats, density, pearson } from "./chart-data";
import { ChartPlot } from "./chart-plot";

const messages = { leo: { chart: { noData: "Not enough data for this chart" } } } as const;

const rows = [
  { month: "2026-01", revenue: 120, orders: 4, price: 12.5, size: 8, x: 1, y: 1, value: 3 },
  { month: "2026-02", revenue: 180, orders: 7, price: 18, size: 12, x: 2, y: 2, value: 7 },
  { month: "2026-03", revenue: 90, orders: 3, price: 9.5, size: 5, x: 3, y: 1, value: 5 },
  { month: "2026-04", revenue: 210, orders: 9, price: 21, size: 15, x: 4, y: 2, value: 9 },
];

const series = [
  { key: "revenue", label: "Выручка" },
  { key: "orders", label: "Заказы" },
];

function spec(shape: ChartType, overrides: Partial<ChartSpec> = {}): ChartSpec {
  return {
    shape,
    x: "month",
    stacked: false,
    series,
    rows,
    ...overrides,
  };
}

const specs: Record<ChartType, ChartSpec> = {
  line: spec("line"),
  bar: spec("bar"),
  scatter: spec("scatter", { x: "price", series: [{ key: "value", label: "Значение" }] }),
  area: spec("area"),
  stacked_bar: spec("stacked_bar", { stacked: true }),
  histogram: spec("histogram", { x: null, series: [{ key: "revenue", label: "Выручка" }], bins: 4 }),
  box: spec("box", { series: [{ key: "revenue", label: "Выручка" }] }),
  heatmap: spec("heatmap", {
    x: null,
    series: [],
    fields: { x: "x", y: "y", value: "value" },
  }),
  correlation: spec("correlation", { x: null }),
  bubble: spec("bubble", {
    x: "price",
    size: "size",
    series: [{ key: "value", label: "Значение" }],
  }),
  pie: spec("pie", { series: [{ key: "revenue", label: "Выручка" }], donut: true }),
  treemap: spec("treemap", { series: [{ key: "revenue", label: "Выручка" }] }),
  waterfall: spec("waterfall", { series: [{ key: "revenue", label: "Выручка" }] }),
  funnel: spec("funnel", { series: [{ key: "revenue", label: "Выручка" }] }),
  sankey: spec("sankey", {
    x: null,
    series: [],
    fields: { source: "month", target: "orders", value: "revenue" },
    rows: [
      { month: "Визит", orders: "Заказ", revenue: 10 },
      { month: "Заказ", orders: "Оплата", revenue: 7 },
      { month: "Визит", orders: "Оплата", revenue: 3 },
    ],
  }),
  radar: spec("radar"),
  candlestick: spec("candlestick", {
    x: "month",
    series: [],
    fields: { open: "revenue", high: "orders", low: "price", close: "size" },
  }),
  gantt: spec("gantt", {
    x: null,
    series: [],
    fields: { label: "month", start: "month", end: "month" },
    rows: [{ month: "2026-01-01" }, { month: "2026-01-05" }, { month: "2026-01-09" }],
  }),
  violin: spec("violin", { series: [{ key: "revenue", label: "Выручка" }] }),
  contour: spec("contour", {
    x: null,
    series: [],
    fields: { x: "x", y: "y", value: "value" },
    rows: [
      { x: 0, y: 0, value: 1 },
      { x: 1, y: 0, value: 2 },
      { x: 0, y: 1, value: 3 },
      { x: 1, y: 1, value: 4 },
    ],
  }),
};

function render(chart: ChartSpec): string {
  const provider = {
    locale: "ru" as const,
    messages,
    children: createElement(ChartPlot, { spec: chart, label: "График" }),
  };
  return renderToStaticMarkup(createElement(IntlProvider, provider));
}

// Recharts defers its <svg> to a browser effect, so the server markup holds its container.
const HAND_DRAWN = new Set<ChartType>(["box", "heatmap", "correlation", "candlestick", "gantt", "violin", "contour"]);

describe("every chart shape", () => {
  for (const shape of Object.keys(specs) as ChartType[]) {
    it(`renders ${shape} with data`, () => {
      const markup = render(specs[shape]);
      expect(markup).toContain(`data-chart-shape="${shape}"`);
      expect(markup.includes("<svg") || markup.includes("recharts-responsive-container")).toBe(true);
      expect(markup.length).toBeGreaterThan(200);
      if (HAND_DRAWN.has(shape)) expect(markup).toContain("<svg");
    });
  }

  it("shows a localized empty state when a shape has no data", () => {
    const markup = render(spec("line", { series: [], rows }));
    expect(markup).toContain("Not enough data for this chart");
  });
});

describe("distribution helpers", () => {
  it("summarises a box and its outliers", () => {
    const stats = boxStats([1, 2, 3, 4, 100]);
    expect(stats).not.toBeNull();
    expect(stats?.median).toBe(3);
    expect(stats?.outliers).toEqual([100]);
  });

  it("correlates paired values and skips gaps", () => {
    expect(pearson([1, 2, 3], [2, 4, 6])).toBeCloseTo(1);
    expect(pearson([1, 2], [1, 2])).toBeCloseTo(1);
    expect(pearson([1], [1])).toBeNull();
  });

  it("estimates a density over the domain", () => {
    const values = density([1, 2, 2, 3], [0, 4], 10);
    expect(values).toHaveLength(10);
    expect(Math.max(...values)).toBeGreaterThan(0);
  });
});
