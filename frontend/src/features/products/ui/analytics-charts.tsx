import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { ChartTooltipContent } from "@/components/ui/chart-tooltip";

import type { Bucket, CategoryRow, CountryRow, ModelRow } from "../model/catalog-analytics";
import { money } from "./format";
import { useRecharts } from "./recharts-provider";

const COUNT: ChartConfig = { count: { label: "Товары", color: "var(--chart-1)" } };
const CATEGORIES: ChartConfig = { products: { label: "Товары", color: "var(--chart-3)" } };
const CATEGORY_PRICES: ChartConfig = { averagePrice: { label: "Средняя закупка", color: "var(--chart-4)" } };
const MODELS: ChartConfig = { products: { label: "Товары", color: "var(--chart-5)" } };
const COUNTRIES: ChartConfig = {
  offers: { label: "Предложения", color: "var(--chart-2)" },
  wins: { label: "Лучшая цена", color: "var(--chart-1)" },
};

const AXIS = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const tickMoney = (value: number) => AXIS.format(value);

export function PriceBucketsChart({ data }: { data: Bucket[] }) {
  const { Bar, BarChart, CartesianGrid, XAxis, YAxis } = useRecharts();
  return (
    <ChartContainer config={COUNT} className="aspect-auto h-64 w-full">
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 18, left: 0 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis
          dataKey="label"
          angle={-18}
          textAnchor="end"
          height={52}
          tickLine={false}
          axisLine={false}
          interval={0}
        />
        <YAxis
          allowDecimals={false}
          width={30}
          tickLine={false}
          axisLine={false}
          tickFormatter={(value) => AXIS.format(value)}
        />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Bar dataKey="count" fill="var(--color-count)" radius={[5, 5, 0, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

export function MarginBucketsChart({ data }: { data: Bucket[] }) {
  const { Bar, BarChart, CartesianGrid, XAxis, YAxis } = useRecharts();
  return (
    <ChartContainer config={COUNT} className="aspect-auto h-64 w-full">
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} interval={0} />
        <YAxis allowDecimals={false} width={30} tickLine={false} axisLine={false} />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Bar dataKey="count" fill="var(--color-count)" radius={[5, 5, 0, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

export function CategoryChart({ data }: { data: CategoryRow[] }) {
  const { Bar, BarChart, CartesianGrid, XAxis, YAxis } = useRecharts();
  return (
    <ChartContainer config={CATEGORIES} className="aspect-auto h-64 w-full">
      <BarChart data={data} layout="vertical" margin={{ top: 12, right: 12, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} />
        <YAxis type="category" dataKey="name" width={112} tickLine={false} axisLine={false} interval={0} />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Bar dataKey="products" fill="var(--color-products)" radius={[0, 5, 5, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

export function ModelChart({ data }: { data: ModelRow[] }) {
  const { Bar, BarChart, CartesianGrid, XAxis, YAxis } = useRecharts();
  return (
    <ChartContainer config={MODELS} className="aspect-auto h-64 w-full">
      <BarChart data={data} layout="vertical" margin={{ top: 12, right: 12, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} />
        <YAxis
          type="category"
          dataKey="name"
          width={128}
          tickLine={false}
          axisLine={false}
          interval={0}
          tickFormatter={(value: string) => (value.length > 20 ? `\u2026${value.slice(-19)}` : value)}
        />
        <ChartTooltip
          content={
            <ChartTooltipContent
              formatter={(value, name, item) => {
                const point = item.payload as ModelRow | undefined;
                return (
                  <div className="grid gap-0.5">
                    <span className="font-medium">{point?.name}</span>
                    <span className="text-muted-foreground">
                      Товаров: {Number(value)} · предложений: {point?.offers}
                    </span>
                    <span className="text-muted-foreground">Средняя закупка: {money(point?.averagePrice ?? 0)}</span>
                    <span className="sr-only">{String(name)}</span>
                  </div>
                );
              }}
            />
          }
        />
        <Bar dataKey="products" fill="var(--color-products)" radius={[0, 5, 5, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

export function CategoryPriceChart({ data }: { data: CategoryRow[] }) {
  const { Bar, BarChart, CartesianGrid, XAxis, YAxis } = useRecharts();
  const prices = data.toSorted((left, right) => right.averagePrice - left.averagePrice);
  return (
    <ChartContainer config={CATEGORY_PRICES} className="aspect-auto h-64 w-full">
      <BarChart data={prices} layout="vertical" margin={{ top: 12, right: 16, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis type="number" tickLine={false} axisLine={false} tickFormatter={tickMoney} />
        <YAxis type="category" dataKey="name" width={112} tickLine={false} axisLine={false} interval={0} />
        <ChartTooltip content={<ChartTooltipContent formatter={(value) => money(Number(value))} />} />
        <Bar dataKey="averagePrice" fill="var(--color-averagePrice)" radius={[0, 5, 5, 0]} />
      </BarChart>
    </ChartContainer>
  );
}

export function CountryChart({ data }: { data: CountryRow[] }) {
  const { Bar, BarChart, CartesianGrid, Legend, XAxis, YAxis } = useRecharts();
  return (
    <ChartContainer config={COUNTRIES} className="aspect-auto h-64 w-full">
      <BarChart data={data} layout="vertical" margin={{ top: 12, right: 12, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" />
        <XAxis type="number" allowDecimals={false} tickLine={false} axisLine={false} />
        <YAxis type="category" dataKey="name" width={112} tickLine={false} axisLine={false} interval={0} />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Legend formatter={(value: string) => <span className="text-muted-foreground text-xs">{value}</span>} />
        <Bar dataKey="offers" name="Предложения" fill="var(--color-offers)" radius={[0, 4, 4, 0]} />
        <Bar dataKey="wins" name="Лучшая цена" fill="var(--color-wins)" radius={[0, 4, 4, 0]} />
      </BarChart>
    </ChartContainer>
  );
}
