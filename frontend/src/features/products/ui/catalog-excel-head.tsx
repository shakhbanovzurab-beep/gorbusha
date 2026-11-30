import { cn } from "cn";

import { HEAD, NUMBER } from "./catalog-excel-styles";

/** The sticky sheet header: every column the catalogue lets a person edit. */
export function CatalogExcelHead() {
  return (
    <thead className="sticky top-0 z-10 bg-muted/60 backdrop-blur">
      <tr className="border-b">
        <th className={cn(HEAD, "w-12 text-end")}>#</th>
        <th className={HEAD}>Название</th>
        <th className={cn(HEAD, "w-36")}>Бренд</th>
        <th className={cn(HEAD, "w-40")}>Категория</th>
        <th className={cn(HEAD, "w-28")}>Память</th>
        <th className={cn(HEAD, "w-28")}>Цвет</th>
        <th className={cn(HEAD, NUMBER, "w-28")}>Закупка</th>
        <th className={cn(HEAD, NUMBER, "w-28")}>Наценка, %</th>
        <th className={cn(HEAD, NUMBER, "w-32")}>Цена продажи</th>
        <th className={cn(HEAD, NUMBER, "w-28")}>Маржа</th>
        <th className={cn(HEAD, NUMBER, "w-24")}>Остаток</th>
        <th className={cn(HEAD, NUMBER, "w-24")}>Предл.</th>
      </tr>
    </thead>
  );
}
