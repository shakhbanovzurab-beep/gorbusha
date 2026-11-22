import { Checkbox } from "@/components/ui/checkbox";
import { TableCell, TableRow } from "@/components/ui/table";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { CatalogRowCells, ProductIdentityCell } from "./catalog-row-cells";
import type { ColumnKey } from "./columns";
import { ProductOffers } from "./product-offers";

interface CatalogRowViewProps {
  row: CatalogRow;
  index: number;
  open: boolean;
  selected: boolean;
  columns: Record<ColumnKey, boolean>;
  span: number;
  onToggle: (key: string, checked: boolean) => void;
  onExpand: (key: string) => void;
  onOpen: (key: string) => void;
}

/** One product row plus, when open, its supplier offers underneath. */
export function CatalogRowView({
  row,
  index,
  open,
  selected,
  columns,
  span,
  onToggle,
  onExpand,
  onOpen,
}: CatalogRowViewProps) {
  const { product } = row;
  const toggleExpand = () => onExpand(product.key);

  return (
    <>
      <TableRow className={selected ? "bg-muted/40" : undefined}>
        <TableCell className="px-3">
          <Checkbox
            checked={selected}
            onCheckedChange={(checked) => onToggle(product.key, checked === true)}
            aria-label={`Выбрать ${product.name}`}
          />
        </TableCell>
        <TableCell className="w-10 px-2 text-end text-muted-foreground text-xs tabular-nums">{index}</TableCell>
        <ProductIdentityCell
          product={product}
          showBrand={columns.brand}
          open={open}
          onExpand={toggleExpand}
          onOpen={() => onOpen(product.key)}
        />
        <CatalogRowCells row={row} columns={columns} onExpand={toggleExpand} />
      </TableRow>
      {open ? (
        <TableRow className="hover:bg-transparent">
          <TableCell colSpan={span} className="bg-muted/20 p-3">
            <ProductOffers offers={product.offers} />
          </TableCell>
        </TableRow>
      ) : null}
    </>
  );
}
