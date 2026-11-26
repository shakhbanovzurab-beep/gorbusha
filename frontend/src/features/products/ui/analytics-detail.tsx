import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import type { Opportunity, ScatterPoint } from "../model/catalog-analytics";
import { integer, money } from "./format";
import { useRecharts } from "./recharts-provider";

const SCATTER: ChartConfig = { margin: { label: "Маржа, %", color: "var(--chart-2)" } };
const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });

export function PriceMarginScatter({ data }: { data: ScatterPoint[] }) {
  const { CartesianGrid, ReferenceLine, Scatter, ScatterChart, XAxis, YAxis, ZAxis } = useRecharts();
  return (
    <ChartContainer config={SCATTER} className="aspect-auto h-72 w-full">
      <ScatterChart margin={{ top: 12, right: 16, bottom: 8, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis
          type="number"
          dataKey="price"
          name="Закупка"
          tickLine={false}
          axisLine={false}
          tickFormatter={(value: number) => COMPACT.format(value)}
        />
        <YAxis
          type="number"
          dataKey="margin"
          name="Маржа"
          width={46}
          tickLine={false}
          axisLine={false}
          tickFormatter={(value: number) => `${COMPACT.format(value)}%`}
        />
        <ZAxis dataKey="offers" range={[30, 180]} />
        <ReferenceLine y={0} stroke="var(--border)" />
        <ChartTooltip
          content={({ active, payload }) => {
            const point = payload?.[0]?.payload as ScatterPoint | undefined;
            if (!active || !point) return null;
            return (
              <div className="rounded-lg border bg-popover p-2.5 text-xs shadow-sm">
                <p className="mb-1 max-w-64 truncate font-medium">{point.name}</p>
                <p className="text-muted-foreground">Закупка: {money(point.price)}</p>
                <p className="text-muted-foreground">Маржа: {point.margin.toFixed(1)}%</p>
                <p className="text-muted-foreground">Предложений: {integer(point.offers)}</p>
              </div>
            );
          }}
        />
        <Scatter data={data} fill="var(--color-margin)" fillOpacity={0.55} stroke="var(--color-margin)" />
      </ScatterChart>
    </ChartContainer>
  );
}

export function OpportunityTable({ data }: { data: Opportunity[] }) {
  return (
    <div className="max-h-72 overflow-auto rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="px-3">Товар</TableHead>
            <TableHead className="px-3 text-end">Лучшая</TableHead>
            <TableHead className="px-3 text-end">Максимум</TableHead>
            <TableHead className="px-3 text-end">Экономия</TableHead>
            <TableHead className="px-3 text-end">Маржа</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.map((item) => (
            <TableRow key={item.name}>
              <TableCell className="max-w-56 truncate px-3" title={item.name}>
                {item.name}
              </TableCell>
              <TableCell className="px-3 text-end tabular-nums">{money(item.best)}</TableCell>
              <TableCell className="px-3 text-end text-muted-foreground tabular-nums">{money(item.highest)}</TableCell>
              <TableCell className="px-3 text-end font-medium text-emerald-600 tabular-nums">
                {money(item.spread)}
              </TableCell>
              <TableCell className="px-3 text-end tabular-nums">{item.margin.toFixed(1)}%</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
