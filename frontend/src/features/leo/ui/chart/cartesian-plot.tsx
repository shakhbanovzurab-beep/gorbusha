"use client";

import type { ReactNode } from "react";

import { useLocale } from "use-intl";

import { ChartContainer } from "@/components/ui/chart";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, seriesConfig } from "../../domain/chart-values";
import { BarPlot } from "./bar-plots";
import { HistogramPlot, WaterfallPlot } from "./bar-variants";
import { xKey } from "./chart-data";
import { histogramBins, plotHeight, tilted } from "./chart-layout";
import { ChartEmpty } from "./chart-svg";
import { AreaPlot, LinePlot } from "./line-area-plots";
import { ScatterPlot } from "./scatter-plot";

/** Recharts charts that share Cartesian axes and the platform's tooltip. */
export function CartesianPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  if (spec.series.length === 0) return <ChartEmpty />;
  let chart: ReactNode;
  switch (spec.shape) {
    case "line":
      chart = <LinePlot spec={spec} locale={locale} />;
      break;
    case "area":
      chart = <AreaPlot spec={spec} locale={locale} />;
      break;
    case "scatter":
      chart = <ScatterPlot spec={spec} locale={locale} bubble={false} />;
      break;
    case "bubble":
      chart = <ScatterPlot spec={spec} locale={locale} bubble />;
      break;
    case "histogram":
      chart = <HistogramPlot spec={spec} locale={locale} />;
      break;
    case "waterfall":
      chart = <WaterfallPlot spec={spec} locale={locale} />;
      break;
    case "stacked_bar":
    case "bar":
      chart = <BarPlot spec={spec} locale={locale} />;
      break;
    default:
      chart = <ChartEmpty />;
  }
  return (
    <ChartContainer
      config={seriesConfig(spec.series)}
      className="aspect-auto w-full"
      style={{ height: heightOf(spec, locale) }}
      role="img"
      aria-label={label}
    >
      {chart}
    </ChartContainer>
  );
}

/** Высота графика по его подписям: горизонтальным столбцам — по категориям, наклонным подписям — с запасом. */
function heightOf(spec: ChartSpec, locale: string): number {
  const horizontal = (spec.shape === "bar" || spec.shape === "stacked_bar") && spec.orientation === "horizontal";
  const labels =
    spec.shape === "histogram"
      ? histogramBins(spec, locale).map((row) => row.bin)
      : spec.rows.map((row) => formatCategory(locale, row[xKey(spec)]));
  return plotHeight(spec.rows.length, spec.series.length, horizontal, !horizontal && tilted(labels));
}
