import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CatalogRowView } from "./catalog-row";
import type { ColumnKey } from "./columns";

interface CatalogTableProps {
  rows: CatalogRow[];
  selected: Set<string>;
  allSelected: boolean;
  onToggleAll: (checked: boolean) => void;
  onToggle: (key: string, checked: boolean) => void;
  expanded: Set<string>;
  onExpand: (key: string) => void;
  columns: Record<ColumnKey, boolean>;
  onOpen: (key: string) => void;
}

/** The catalogue table: one row per product, expandable into every supplier's offer. */
export function CatalogTable({
  rows,
  selected,
  allSelected,
  onToggleAll,
  onToggle,
  expanded,
  onExpand,
  columns,
  onOpen,
}: CatalogTableProps) {
  const span =
    4 +
    Number(columns.offers) +
    Number(columns.markup) +
    Number(columns.sale) +
    Number(columns.margin) +
    Number(columns.stock) +
    Number(columns.updated);

  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <Table className="min-w-[860px]">
        <TableHeader className="sticky top-0 z-10 bg-card">
          <TableRow className="bg-muted/40">
            <TableHead className="w-10 px-3">
              <Checkbox
                checked={allSelected}
                onCheckedChange={(checked) => onToggleAll(checked === true)}
                aria-label="Выбрать все"
              />
            </TableHead>
            <TableHead className="w-10 px-2 text-end">#</TableHead>
            <TableHead className="px-3 text-start">Товар</TableHead>
            <TableHead className="px-3 text-start">Лучшая закупка</TableHead>
            {columns.offers ? <TableHead className="px-3 text-end">Предложений</TableHead> : null}
            {columns.markup ? <TableHead className="px-3 text-end">Наценка</TableHead> : null}
            {columns.sale ? <TableHead className="px-3 text-end">Цена продажи</TableHead> : null}
            {columns.margin ? <TableHead className="px-3 text-end">Маржа</TableHead> : null}
            {columns.stock ? <TableHead className="px-3 text-end">Остаток</TableHead> : null}
            {columns.updated ? <TableHead className="px-3 text-start">Обновлено</TableHead> : null}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, index) => (
            <CatalogRowView
              key={row.product.key}
              row={row}
              index={index + 1}
              open={expanded.has(row.product.key)}
              selected={selected.has(row.product.key)}
              columns={columns}
              span={span}
              onToggle={onToggle}
              onExpand={onExpand}
              onOpen={onOpen}
            />
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
