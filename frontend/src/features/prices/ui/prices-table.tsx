import { FileSearch, FileSpreadsheet, MoreHorizontal, RefreshCw, Trash2 } from "lucide-react";
import { useFormatter, useLocale, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatBytes } from "@/i18n/format-units";

import type { PriceList } from "../domain/contracts";
import { PriceStatusBadge } from "./price-status-badge";

interface PricesTableProps {
  priceLists: PriceList[];
  supplierName: (id: string) => string;
  onOpen: (priceList: PriceList) => void;
  onReplace: (priceList: PriceList) => void;
  onDelete: (priceList: PriceList) => void;
}

type Actions = Pick<PricesTableProps, "onOpen" | "onReplace" | "onDelete">;

/** Open, replace or delete one price list; the same menu serves the table and the narrow-screen cards. */
function RowMenu({ priceList, onOpen, onReplace, onDelete }: { priceList: PriceList } & Actions) {
  const t = useTranslations("prices");
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={t("table.actions")}>
          <MoreHorizontal />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => onOpen(priceList)}>
          <FileSearch />
          {t("table.open")}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => onReplace(priceList)}>
          <RefreshCw />
          {t("table.replace")}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={() => onDelete(priceList)}>
          <Trash2 />
          {t("table.delete")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function FileIcon() {
  return (
    <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted">
      <FileSpreadsheet className="size-4 text-muted-foreground" aria-hidden="true" />
    </span>
  );
}

/**
 * Every imported price list: the file, its supplier, how much was parsed, when, and what can be done with it.
 * A table from `md` up; below that the same facts as compact cards, where six columns would not fit.
 */
export function PricesTable({ priceLists, supplierName, onOpen, onReplace, onDelete }: PricesTableProps) {
  const t = useTranslations("prices");
  const format = useFormatter();
  const locale = useLocale();
  const actions = { onOpen, onReplace, onDelete };

  return (
    <>
      <div className="flex flex-col divide-y rounded-xl border bg-card md:hidden">
        {priceLists.map((priceList) => (
          <div key={priceList.id} className="flex flex-col gap-2.5 p-3">
            <div className="flex items-start gap-2.5">
              <FileIcon />
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <button
                  type="button"
                  onClick={() => onOpen(priceList)}
                  className="max-w-full truncate text-start font-medium text-sm hover:underline focus-visible:underline focus-visible:outline-none"
                >
                  {priceList.file_name}
                </button>
                <span className="flex min-w-0 items-center gap-1.5 text-muted-foreground text-xs">
                  <span className="truncate" dir="auto">
                    {supplierName(priceList.supplier_id)}
                  </span>
                  <span aria-hidden="true">·</span>
                  <span className="shrink-0 tabular-nums">{formatBytes(locale, priceList.file_size)}</span>
                </span>
              </div>
              <RowMenu priceList={priceList} {...actions} />
            </div>
            <div className="flex items-center justify-between gap-2 ps-10">
              <PriceStatusBadge status={priceList.status} />
              <span className="text-muted-foreground text-xs">
                {format.dateTime(new Date(priceList.uploaded_at), "shortDateTime")}
                {priceList.items_count > 0
                  ? ` · ${format.number(priceList.items_count, "integer")} ${t("table.itemsShort")}`
                  : null}
              </span>
            </div>
          </div>
        ))}
      </div>

      <div className="hidden overflow-hidden rounded-xl border bg-card md:block">
        <Table>
          <TableHeader>
            <TableRow className="bg-muted/50">
              <TableHead className="px-4 text-start">{t("table.file")}</TableHead>
              <TableHead className="px-4 text-start">{t("table.supplier")}</TableHead>
              <TableHead className="px-4 text-end">{t("table.items")}</TableHead>
              <TableHead className="hidden px-4 text-start lg:table-cell">{t("table.uploaded")}</TableHead>
              <TableHead className="px-4 text-start">{t("table.status")}</TableHead>
              <TableHead className="w-10 px-2 text-end">
                <span className="sr-only">{t("table.actions")}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {priceLists.map((priceList) => (
              <TableRow key={priceList.id}>
                <TableCell className="px-4 py-3">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <FileIcon />
                    <div className="flex min-w-0 flex-col">
                      <button
                        type="button"
                        onClick={() => onOpen(priceList)}
                        className="max-w-full truncate text-start font-medium hover:underline focus-visible:underline focus-visible:outline-none"
                      >
                        {priceList.file_name}
                      </button>
                      <span className="truncate text-muted-foreground text-xs tabular-nums">
                        {formatBytes(locale, priceList.file_size)}
                      </span>
                    </div>
                  </div>
                </TableCell>
                <TableCell className="max-w-48 px-4">
                  <span className="truncate" dir="auto">
                    {supplierName(priceList.supplier_id)}
                  </span>
                </TableCell>
                <TableCell className="px-4 text-end tabular-nums">
                  {priceList.items_count > 0 ? format.number(priceList.items_count, "integer") : "—"}
                </TableCell>
                <TableCell className="hidden px-4 whitespace-nowrap text-muted-foreground lg:table-cell">
                  {format.dateTime(new Date(priceList.uploaded_at), "shortDateTime")}
                </TableCell>
                <TableCell className="px-4">
                  <PriceStatusBadge status={priceList.status} />
                </TableCell>
                <TableCell className="px-2 text-end">
                  <div className="flex justify-end">
                    <RowMenu priceList={priceList} {...actions} />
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
