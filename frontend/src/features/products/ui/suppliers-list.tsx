import { Building2, MoreHorizontal, Pencil, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { SupplierStats } from "@/features/prices/api/prices-api";

import { integer, shortDate } from "./format";

/** The suppliers as a table from `md` up and as cards below it; the tab owns the dialogs. */
export function SuppliersList({
  rows,
  onRename,
  onDelete,
}: {
  rows: SupplierStats[];
  onRename: (row: SupplierStats) => void;
  onDelete: (row: SupplierStats) => void;
}) {
  return (
    <>
      <div className="flex flex-col divide-y rounded-xl border bg-card md:hidden">
        {rows.map((row) => (
          <div key={row.id} className="flex items-start gap-2.5 p-3">
            <SupplierIcon />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="truncate font-medium text-sm" dir="auto">
                {row.name}
              </span>
              <span className="text-muted-foreground text-xs">
                {integer(row.priceLists)} прайсов · {integer(row.offers)} предложений
              </span>
              <span className="text-muted-foreground text-xs">
                {row.lastUploadedAt ? `Загружен ${shortDate(row.lastUploadedAt)}` : "Прайсов ещё нет"}
              </span>
            </div>
            <SupplierMenu row={row} onRename={onRename} onDelete={onDelete} />
          </div>
        ))}
      </div>

      <div className="hidden overflow-hidden rounded-xl border bg-card md:block">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/50">
              <TableHead className="px-4 text-start">Поставщик</TableHead>
              <TableHead className="px-4 text-end">Прайсы</TableHead>
              <TableHead className="px-4 text-end">Предложения</TableHead>
              <TableHead className="hidden px-4 text-start lg:table-cell">Последняя загрузка</TableHead>
              <TableHead className="w-10 px-2 text-end">
                <span className="sr-only">Действия</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.id}>
                <TableCell className="px-4 py-3">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <SupplierIcon />
                    <span className="truncate font-medium" dir="auto">
                      {row.name}
                    </span>
                  </div>
                </TableCell>
                <TableCell className="px-4 text-end tabular-nums">{integer(row.priceLists)}</TableCell>
                <TableCell className="px-4 text-end tabular-nums">{integer(row.offers)}</TableCell>
                <TableCell className="hidden px-4 whitespace-nowrap text-muted-foreground lg:table-cell">
                  {row.lastUploadedAt ? shortDate(row.lastUploadedAt) : "—"}
                </TableCell>
                <TableCell className="px-2 text-end">
                  <div className="flex justify-end">
                    <SupplierMenu row={row} onRename={onRename} onDelete={onDelete} />
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}

function SupplierIcon() {
  return (
    <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted">
      <Building2 className="size-4 text-muted-foreground" aria-hidden="true" />
    </span>
  );
}

function SupplierMenu({
  row,
  onRename,
  onDelete,
}: {
  row: SupplierStats;
  onRename: (row: SupplierStats) => void;
  onDelete: (row: SupplierStats) => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={`Действия: ${row.name}`}>
          <MoreHorizontal />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => onRename(row)}>
          <Pencil />
          Переименовать
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={() => onDelete(row)}>
          <Trash2 />
          Удалить
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
