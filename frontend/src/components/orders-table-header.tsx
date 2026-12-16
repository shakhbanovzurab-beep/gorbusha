import type { ReactNode } from "react";

import { TableHead, TableHeader, TableRow } from "@/components/ui/table";

/**
 * Общая шапка таблицы заказов: очередь покупателя и закупки магазина различаются только подписью
 * второй колонки — «Магазин» или «Поставщик».
 */
export function OrdersTableHeader({ partyLabel, leading }: { partyLabel: string; leading?: ReactNode }) {
  return (
    <TableHeader>
      <TableRow className="bg-muted/40">
        {leading ? <TableHead className="w-10 px-3">{leading}</TableHead> : null}
        <TableHead className="px-4 text-start">Заказ</TableHead>
        <TableHead className="px-3 text-start">{partyLabel}</TableHead>
        <TableHead className="px-3 text-start">Состав</TableHead>
        <TableHead className="px-3 text-end">Сумма</TableHead>
        <TableHead className="px-3 text-start">Оплата</TableHead>
        <TableHead className="px-3 text-start">Доставка</TableHead>
        <TableHead className="px-3 text-start">Создан</TableHead>
        <TableHead className="px-3 text-start">Статус</TableHead>
        <TableHead className="w-10 px-3" />
      </TableRow>
    </TableHeader>
  );
}
