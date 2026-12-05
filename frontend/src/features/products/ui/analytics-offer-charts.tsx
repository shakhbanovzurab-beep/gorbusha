import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { PriceListWin, StockSlice } from "../model/catalog-analytics";
import { useRecharts } from "./recharts-provider";

const WINS: ChartConfig = {
  wins: { label: "Лучшая цена", color: "var(--chart-2)" },
  offers: { label: "Предложения", color: "var(--chart-3)" },
};
const STOCK: ChartConfig = {
  "В наличии": { label: "В наличии", color: "var(--chart-1)" },
  "Нет в наличии": { label: "Нет в наличии", color: "var(--chart-4)" },
  "Не указан": { label: "Не указан", color: "var(--chart-3)" },
};
const STOCK_COLORS = ["var(--chart-1)", "var(--chart-4)", "var(--chart-3)"];

export function PriceListWinsChart({ data }: { data: PriceListWin[] }) {
  const { Bar, BarChart, CartesianGrid, Legend, XAxis, YAxis } = useRecharts();
  return (
    <ChartContainer config={WINS} className="aspect-auto h-64 w-full">
      <BarChart data={data} layout="vertical" margin={{ top: 12, right: 12, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} />
        <YAxis
          type="category"
          dataKey="name"
          width={112}
          tickLine={false}
          axisLine={false}
          interval={0}
          tickFormatter={(value: string) => (value.length > 16 ? `${value.slice(0, 15)}…` : value)}
        />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Legend formatter={(value: string) => <span className="text-muted-foreground text-xs">{value}</span>} />
        <Bar dataKey="offers" name="Предложения" fill="var(--color-offers)" radius={[0, 4, 4, 0]} />
        <Bar dataKey="wins" name="Лучшая цена" fill="var(--color-wins)" radius={[0, 4, 4, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

export function StockChart({ data }: { data: StockSlice[] }) {
  const { Cell, Legend, Pie, PieChart } = useRecharts();
  return (
    <ChartContainer config={STOCK} className="aspect-auto h-64 w-full">
      <PieChart>
        <ChartTooltip content={<ChartTooltipContent />} />
        <Pie
          data={data}
          dataKey="value"
          nameKey="name"
          innerRadius={54}
          outerRadius={84}
          paddingAngle={2}
          strokeWidth={0}
        >
          {data.map((slice, index) => (
            <Cell key={slice.name} fill={STOCK_COLORS[index % STOCK_COLORS.length]} />
          ))}
        </Pie>
        <Legend formatter={(value: string) => <span className="text-muted-foreground text-xs">{value}</span>} />
      </PieChart>
    </ChartContainer>
  );
}
