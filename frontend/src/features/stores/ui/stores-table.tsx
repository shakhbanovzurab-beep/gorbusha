import { ChevronRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import type { Store } from "../domain/store";
import { date, initials, integer, money } from "./format";
import { StoreStatusBadge } from "./status-badge";

/** The registered shops: one row per client, opened in a side panel. */
export function StoresTable({ stores, onOpen }: { stores: Store[]; onOpen: (store: Store) => void }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table className="min-w-[980px]">
        <TableHeader>
          <TableRow className="bg-muted/40">
            <TableHead className="px-4 text-start">Магазин</TableHead>
            <TableHead className="px-3 text-start">Город</TableHead>
            <TableHead className="px-3 text-start">Контакт</TableHead>
            <TableHead className="px-3 text-start">Тариф</TableHead>
            <TableHead className="px-3 text-end">Заказы</TableHead>
            <TableHead className="px-3 text-end">Оборот</TableHead>
            <TableHead className="px-3 text-start">Регистрация</TableHead>
            <TableHead className="px-3 text-start">Статус</TableHead>
            <TableHead className="w-10 px-3" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {stores.map((store) => (
            <TableRow
              key={store.id}
              tabIndex={0}
              onClick={() => onOpen(store)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onOpen(store);
                }
              }}
              className="cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none"
            >
              <TableCell className="px-4 py-2.5">
                <div className="flex items-center gap-3">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted font-medium text-muted-foreground text-xs">
                    {initials(store.name)}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-medium">{store.name}</p>
                    <p className="truncate text-muted-foreground text-xs">{store.email}</p>
                  </div>
                </div>
              </TableCell>
              <TableCell className="px-3 py-2.5">{store.city}</TableCell>
              <TableCell className="px-3 py-2.5">
                <p>{store.contact}</p>
                <p className="text-muted-foreground text-xs tabular-nums">{store.phone}</p>
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <Badge variant="outline">{store.plan}</Badge>
              </TableCell>
              <TableCell className="px-3 py-2.5 text-end tabular-nums">{integer(store.orders)}</TableCell>
              <TableCell className="px-3 py-2.5 text-end font-medium tabular-nums">{money(store.revenue)}</TableCell>
              <TableCell className="px-3 py-2.5 text-muted-foreground">{date(store.registeredAt)}</TableCell>
              <TableCell className="px-3 py-2.5">
                <StoreStatusBadge status={store.status} />
              </TableCell>
              <TableCell className="px-3 py-2.5">
                <ChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
