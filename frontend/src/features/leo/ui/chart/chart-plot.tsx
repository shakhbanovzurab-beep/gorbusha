"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import type { ReactNode } from "react";

import type { ChartSpec, ChartType } from "../../domain/artifacts";
import { CandlestickPlot } from "./candlestick-plot";
import { CartesianPlot } from "./cartesian-plot";
import { ChartEmpty } from "./chart-svg";
import { ContourPlot } from "./contour-plot";
import { DistributionPlot } from "./distribution-plot";
import { GanttPlot } from "./gantt-plot";
import { HeatmapPlot } from "./heatmap-plot";
import { RadialPlot } from "./radial-plots";
import { SankeyPlot } from "./sankey-plot";
import { TreemapPlot } from "./treemap-plot";

type Family =
  | "cartesian"
  | "radial"
  | "matrix"
  | "treemap"
  | "sankey"
  | "distribution"
  | "candlestick"
  | "gantt"
  | "contour"
  | "none";

const FAMILY: Record<ChartType, Family> = {
  line: "cartesian",
  bar: "cartesian",
  scatter: "cartesian",
  area: "cartesian",
  stacked_bar: "cartesian",
  histogram: "cartesian",
  bubble: "cartesian",
  waterfall: "cartesian",
  pie: "radial",
  funnel: "radial",
  radar: "radial",
  heatmap: "matrix",
  correlation: "matrix",
  treemap: "treemap",
  sankey: "sankey",
  box: "distribution",
  violin: "distribution",
  candlestick: "candlestick",
  gantt: "gantt",
  contour: "contour",
};

const PLOTS: Record<Family, (spec: ChartSpec, label: string) => ReactNode> = {
  cartesian: (spec, label) => <CartesianPlot spec={spec} label={label} />,
  radial: (spec, label) => <RadialPlot spec={spec} label={label} />,
  matrix: (spec, label) => <HeatmapPlot spec={spec} label={label} />,
  treemap: (spec, label) => <TreemapPlot spec={spec} label={label} />,
  sankey: (spec, label) => <SankeyPlot spec={spec} label={label} />,
  distribution: (spec, label) => <DistributionPlot spec={spec} label={label} />,
  candlestick: (spec, label) => <CandlestickPlot spec={spec} label={label} />,
  gantt: (spec, label) => <GanttPlot spec={spec} label={label} />,
  contour: (spec, label) => <ContourPlot spec={spec} label={label} />,
  none: () => <ChartEmpty />,
};

/*
 * Один график по спецификации инструмента: строки посчитал сервер, кабинет выбирает форму.
 * Двадцать форм делятся на четыре семьи — декартовы, полярные, матричные и рисованные вручную.
 */
export function ChartPlot({ spec, label }: { readonly spec: ChartSpec; readonly label: string }) {
  const family = FAMILY[spec.shape] ?? "none";
  return (
    <div data-chart-shape={spec.shape} className="contents">
      {PLOTS[family](spec, label)}
    </div>
  );
}
