"use client";

import { useLocale } from "use-intl";

import type { ChartSpec } from "../../domain/artifacts";
import { AxisTicks } from "./chart-axis";
import { niceDomain } from "./chart-data";
import { band, CHART_HEIGHT, CHART_WIDTH, MARGIN, PLOT_WIDTH } from "./chart-geometry";
import { ChartEmpty, ChartSvg, useChartTooltip } from "./chart-svg";
import { groupsOf } from "./distribution-groups";
import { BoxShape, ViolinShape } from "./distribution-shapes";

function DistributionShapes({
  spec,
  groups,
  domain,
  locale,
}: {
  spec: ChartSpec;
  groups: ReturnType<typeof groupsOf>;
  domain: [number, number];
  locale: string;
}) {
  const show = useChartTooltip();
  return (
    <>
      {groups.map((group) =>
        spec.shape === "violin" ? (
          <ViolinShape
            key={`${group.label}-${group.index}`}
            group={group}
            count={groups.length}
            domain={domain}
            locale={locale}
            show={show}
          />
        ) : (
          <BoxShape
            key={`${group.label}-${group.index}`}
            group={group}
            count={groups.length}
            domain={domain}
            locale={locale}
            show={show}
          />
        ),
      )}
    </>
  );
}

/** Box and violin plots: the distribution of each series or of each x category. */
export function DistributionPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  const groups = groupsOf(spec);
  const values = groups.flatMap((group) => group.values);
  if (groups.length === 0 || values.length === 0) return <ChartEmpty />;
  const domain = niceDomain(values);
  const valueTicks = Array.from({ length: 5 }, (_, index) => domain[0] + ((domain[1] - domain[0]) * index) / 4);
  const width = PLOT_WIDTH / Math.max(groups.length, 1);
  return (
    <ChartSvg viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} label={label}>
      <AxisTicks locale={locale} domain={domain} ticks={valueTicks} />
      <DistributionShapes spec={spec} groups={groups} domain={domain} locale={locale} />
      {groups.map((group) => (
        <text
          key={`label-${group.label}-${group.index}`}
          x={band(groups.length)(group.index)}
          y={CHART_HEIGHT - MARGIN.bottom + 16}
          textAnchor="middle"
          fill="var(--muted-foreground)"
          fontSize={9}
        >
          {group.label.length * 5 > width
            ? `${group.label.slice(0, Math.max(Math.floor(width / 5) - 1, 1))}…`
            : group.label}
        </text>
      ))}
    </ChartSvg>
  );
}
