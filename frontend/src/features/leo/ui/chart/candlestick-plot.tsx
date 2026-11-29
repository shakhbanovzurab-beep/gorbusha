// biome-ignore-all lint/a11y/noStaticElementInteractions: an SVG hover is a pointer aid; the table shows the same values in text.
"use client";

import { useLocale, useTranslations } from "use-intl";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory, formatValue } from "../../domain/chart-values";
import { AxisTicks, CategoryLabels } from "./chart-axis";
import { clipped, field, niceDomain, numeric, ticks, xKey } from "./chart-data";
import { band, CHART_HEIGHT, CHART_WIDTH, PLOT_WIDTH, yScale } from "./chart-geometry";
import { ChartEmpty, ChartSvg, useChartTooltip } from "./chart-svg";

type Candle = {
  label: string;
  open: number;
  high: number;
  low: number;
  close: number;
};

function candlesOf(spec: ChartSpec): Candle[] {
  const openKey = field(spec, "open");
  const highKey = field(spec, "high");
  const lowKey = field(spec, "low");
  const closeKey = field(spec, "close");
  const x = xKey(spec);
  const candles: Candle[] = [];
  for (const row of spec.rows) {
    const open = numeric(row[openKey]);
    const high = numeric(row[highKey]);
    const low = numeric(row[lowKey]);
    const close = numeric(row[closeKey]);
    if (open === null || high === null || low === null || close === null) continue;
    candles.push({ label: String(row[x] ?? ""), open, high, low, close });
  }
  return candles;
}

function Candles({ candles, domain }: { candles: Candle[]; domain: [number, number] }) {
  const locale = useLocale();
  const t = useTranslations("leo");
  const show = useChartTooltip();
  const scale = yScale(domain);
  const at = band(candles.length);
  const width = Math.min((PLOT_WIDTH / candles.length) * 0.56, 18);
  return (
    <>
      {candles.map((candle, index) => {
        const center = at(index);
        const up = candle.close >= candle.open;
        const color = up ? "var(--chart-2)" : "var(--destructive)";
        const top = scale(Math.max(candle.open, candle.close));
        const bottom = scale(Math.min(candle.open, candle.close));
        const tooltip = (event: { clientX: number; clientY: number }) =>
          show(event, formatCategory(locale, candle.label), [
            `${t("chart.stat.open")} ${formatValue(locale, candle.open)}`,
            `${t("chart.stat.high")} ${formatValue(locale, candle.high)}`,
            `${t("chart.stat.low")} ${formatValue(locale, candle.low)}`,
            `${t("chart.stat.close")} ${formatValue(locale, candle.close)}`,
          ]);
        return (
          <g
            key={`${candle.label}-${candle.open}-${candle.high}-${candle.low}-${candle.close}`}
            onMouseEnter={tooltip}
            onMouseMove={tooltip}
          >
            <line
              x1={center}
              x2={center}
              y1={scale(candle.high)}
              y2={scale(candle.low)}
              stroke={color}
              strokeWidth={1.5}
            />
            <rect
              x={center - width / 2}
              y={top}
              width={width}
              height={Math.max(bottom - top, 1.5)}
              rx={1}
              fill={up ? color : "var(--background)"}
              stroke={color}
              strokeWidth={1.5}
            />
          </g>
        );
      })}
      <CategoryLabels
        labels={candles.map((candle) => clipped(formatCategory(locale, candle.label), PLOT_WIDTH / candles.length, 5))}
        width={PLOT_WIDTH / candles.length}
      />
    </>
  );
}

export function CandlestickPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  const candles = candlesOf(spec);
  if (candles.length === 0) return <ChartEmpty />;
  const domain = niceDomain(candles.flatMap((candle) => [candle.low, candle.high]));
  return (
    <ChartSvg viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} label={label}>
      <AxisTicks locale={locale} domain={domain} ticks={ticks(domain)} />
      <Candles candles={candles} domain={domain} />
    </ChartSvg>
  );
}
