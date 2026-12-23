import { cn } from "cn";

import { integer } from "../model/format";

const FEW_LEFT = 3;

/** Stock as a coloured label: none, few left or in stock; an unknown quantity is a dash. */
export function StockBadge({ stock }: { stock: number | null }) {
  if (stock === null) return <span className="text-muted-foreground text-sm">—</span>;
  const tone =
    stock === 0
      ? "bg-destructive/10 text-destructive"
      : stock <= FEW_LEFT
        ? "bg-amber-500/15 text-amber-700 dark:text-amber-400"
        : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400";
  return (
    <span className={cn("whitespace-nowrap rounded-full px-2 py-0.5 font-medium text-xs tabular-nums", tone)}>
      {stock === 0 ? "нет" : `${integer(stock)} шт`}
    </span>
  );
}
