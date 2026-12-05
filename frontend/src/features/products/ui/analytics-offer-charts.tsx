import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { StockSlice } from "../model/catalog-analytics";
import { useRecharts } from "./recharts-provider";

const STOCK: ChartConfig = {
  "В наличии": { label: "В наличии", color: "var(--chart-1)" },
  "Нет в наличии": { label: "Нет в наличии", color: "var(--chart-4)" },
  "Не указан": { label: "Не указан", color: "var(--chart-3)" },
};
const STOCK_COLORS = ["var(--chart-1)", "var(--chart-4)", "var(--chart-3)"];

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
