import { formatTick } from "../../domain/chart-values";
import { band, CHART_HEIGHT, CHART_WIDTH, MARGIN, yScale } from "./chart-geometry";

/** Horizontal grid lines and value labels of a hand-drawn chart. */
export function AxisTicks({ locale, domain, ticks }: { locale: string; domain: [number, number]; ticks: number[] }) {
  const scale = yScale(domain);
  return (
    <g>
      {ticks.map((tick) => (
        <g key={tick}>
          <line
            x1={MARGIN.left}
            x2={CHART_WIDTH - MARGIN.right}
            y1={scale(tick)}
            y2={scale(tick)}
            stroke="var(--border)"
            strokeWidth={1}
          />
          <text x={MARGIN.left - 8} y={scale(tick) + 4} textAnchor="end" fill="var(--muted-foreground)" fontSize={10}>
            {formatTick(locale, tick)}
          </text>
        </g>
      ))}
    </g>
  );
}

/** Category labels under a hand-drawn chart, clipped to their band. */
export function CategoryLabels({ labels, width, y }: { labels: string[]; width: number; y?: number }) {
  const at = band(labels.length);
  const lineY = y ?? CHART_HEIGHT - MARGIN.bottom + 16;
  return (
    <g>
      {labels.map((label, index) => (
        <text
          key={`${label}-${at(index).toFixed(2)}`}
          x={at(index)}
          y={lineY}
          textAnchor="middle"
          fill="var(--muted-foreground)"
          fontSize={9}
        >
          {label.length * 5 > width ? `${label.slice(0, Math.max(Math.floor(width / 5) - 1, 1))}…` : label}
        </text>
      ))}
    </g>
  );
}
