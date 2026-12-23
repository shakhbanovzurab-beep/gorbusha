"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { Sankey } from "recharts";
import { useLocale } from "use-intl";

import { ChartContainer, ChartTooltip } from "@/components/ui/chart";

import type { ChartSpec } from "../../domain/artifacts";
import { formatValue } from "../../domain/chart-values";
import { field, numeric } from "./chart-data";
import { ChartEmpty } from "./chart-svg";

type NodeShape = {
  x: number;
  y: number;
  width: number;
  height: number;
  payload?: { name?: string; depth?: number };
};

type LinkTip = {
  name?: string;
  value?: number;
  payload?: {
    source?: { name?: string };
    target?: { name?: string };
    value?: number;
  };
};

function SankeyNode({ x, y, width, height, payload }: NodeShape) {
  const name = payload?.name ?? "";
  const left = (payload?.depth ?? 0) === 0;
  return (
    <g>
      <rect x={x} y={y} width={width} height={height} rx={2} fill="var(--chart-1)" />
      <text
        x={left ? x - 6 : x + width + 6}
        y={y + height / 2 + 3}
        textAnchor={left ? "end" : "start"}
        fill="var(--muted-foreground)"
        fontSize={9}
      >
        {name}
      </text>
    </g>
  );
}

function SankeyTooltip({
  active,
  payload,
  locale,
}: {
  active?: boolean;
  payload?: ReadonlyArray<LinkTip>;
  locale: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="grid gap-1 rounded-lg border border-border/50 bg-background px-2.5 py-1.5 text-xs shadow-xl">
      {payload.map((item) => {
        const link = item.payload;
        const title =
          link?.source?.name && link.target?.name ? `${link.source.name} → ${link.target.name}` : (item.name ?? "");
        return (
          <div key={`${title}-${link?.value ?? item.value ?? 0}`} className="flex items-center justify-between gap-4">
            <span className="text-muted-foreground">{title}</span>
            <span className="font-medium font-mono text-foreground tabular-nums">
              {formatValue(locale, link?.value ?? item.value ?? null)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function SankeyPlot({ spec, label }: { spec: ChartSpec; label: string }) {
  const locale = useLocale();
  const sourceKey = field(spec, "source");
  const targetKey = field(spec, "target");
  const valueKey = field(spec, "value");
  const links = spec.rows
    .map((row) => ({
      source: String(row[sourceKey] ?? ""),
      target: String(row[targetKey] ?? ""),
      value: numeric(row[valueKey]) ?? 0,
    }))
    .filter((link) => link.source && link.target && link.value > 0);
  const names = [...new Set(links.flatMap((link) => [link.source, link.target]))];
  if (links.length === 0 || names.length < 2) return <ChartEmpty />;
  const index = new Map(names.map((name, at) => [name, at]));
  return (
    <ChartContainer
      config={{ value: { label: spec.series[0]?.label ?? "" } }}
      className="aspect-auto h-52 w-full"
      role="img"
      aria-label={label}
    >
      <Sankey
        width={640}
        height={208}
        data={{
          nodes: names.map((name) => ({ name })),
          links: links.map((link) => ({
            source: index.get(link.source)!,
            target: index.get(link.target)!,
            value: link.value,
          })),
        }}
        nodePadding={12}
        nodeWidth={10}
        linkCurvature={0.45}
        margin={{ top: 8, right: 96, bottom: 8, left: 96 }}
        node={SankeyNode}
        link={{ stroke: "var(--chart-2)", strokeOpacity: 0.35 }}
      >
        <ChartTooltip content={<SankeyTooltip locale={locale} />} />
      </Sankey>
    </ChartContainer>
  );
}
