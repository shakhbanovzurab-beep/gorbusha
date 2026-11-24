import { useFormatter, useLocale, useTranslations } from "use-intl";

import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatBytes } from "@/i18n/format-units";

import type { PriceList, Supplier } from "../domain/contracts";
import { FileIcon, RowMenu } from "./price-row-parts";
import { PriceStatusBadge } from "./price-status-badge";
import { SupplierSelect } from "./supplier-select";

export interface PriceSelection {
  selected: ReadonlySet<string>;
  onToggle: (id: string, selected: boolean) => void;
  onToggleAll: (selected: boolean) => void;
  /** Already translated by the caller: the table itself carries no bulk copy. */
  selectLabel: string;
  selectAllLabel: string;
}

interface PricesTableProps {
  priceLists: PriceList[];
  suppliers: Supplier[];
  onSupplierChange: (priceList: PriceList, supplierId: string) => void;
  onOpen: (priceList: PriceList) => void;
  onReplace: (priceList: PriceList) => void;
  onDelete: (priceList: PriceList) => void;
  selection?: PriceSelection;
}

/**
 * Every imported price list: the file, its supplier, how much was parsed, when, and what can be done with it.
 * A table from `md` up; below that the same facts as compact cards, where six columns would not fit.
 */
export function PricesTable({
  priceLists,
  suppliers,
  onSupplierChange,
  onOpen,
  onReplace,
  onDelete,
  selection,
}: PricesTableProps) {
  const t = useTranslations("prices");
  const format = useFormatter();
  const locale = useLocale();
  const actions = { onOpen, onReplace, onDelete };
  const selected = selection?.selected ?? new Set<string>();
  const allSelected = priceLists.length > 0 && priceLists.every((list) => selected.has(list.id));
  const someSelected = priceLists.some((list) => selected.has(list.id));

  return (
    <>
      <div className="flex flex-col divide-y rounded-xl border bg-card md:hidden">
        {priceLists.map((priceList) => (
          <div key={priceList.id} className="flex flex-col gap-2.5 p-3">
            <div className="flex items-start gap-2.5">
              {selection ? (
                <Checkbox
                  checked={selected.has(priceList.id)}
                  onCheckedChange={(value) => selection.onToggle(priceList.id, value === true)}
                  aria-label={selection.selectLabel}
                  className="mt-2 shrink-0"
                />
              ) : null}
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
                  <SupplierSelect
                    suppliers={suppliers}
                    value={priceList.supplier_id}
                    disabled={priceList.status === "processing"}
                    onChange={(supplierId) => onSupplierChange(priceList, supplierId)}
                    className="h-7 max-w-52 text-xs"
                  />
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
              {selection ? (
                <TableHead className="w-10 px-3">
                  <Checkbox
                    checked={allSelected ? true : someSelected ? "indeterminate" : false}
                    onCheckedChange={(value) => selection.onToggleAll(value === true)}
                    aria-label={selection.selectAllLabel}
                  />
                </TableHead>
              ) : null}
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
              <TableRow key={priceList.id} data-selected={selected.has(priceList.id) || undefined}>
                {selection ? (
                  <TableCell className="px-3">
                    <Checkbox
                      checked={selected.has(priceList.id)}
                      onCheckedChange={(value) => selection.onToggle(priceList.id, value === true)}
                      aria-label={selection.selectLabel}
                    />
                  </TableCell>
                ) : null}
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
                <TableCell className="max-w-56 px-4">
                  <SupplierSelect
                    suppliers={suppliers}
                    value={priceList.supplier_id}
                    disabled={priceList.status === "processing"}
                    onChange={(supplierId) => onSupplierChange(priceList, supplierId)}
                    className="w-full max-w-56"
                  />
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
