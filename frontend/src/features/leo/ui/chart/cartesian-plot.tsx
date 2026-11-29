"use client";

import type { ReactNode } from "react";

import { useLocale } from "use-intl";

import { ChartContainer } from "@/components/ui/chart";

import type { ChartSpec } from "../../domain/artifacts";
import { seriesConfig } from "../../domain/chart-values";
import { BarPlot, HistogramPlot, WaterfallPlot } from "./bar-plots";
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
      className="aspect-auto h-52 w-full"
      role="img"
      aria-label={label}
    >
      {chart}
    </ChartContainer>
  );
}
