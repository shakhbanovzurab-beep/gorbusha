"use client";

import type { StoreMarkup } from "../domain/markup";
import type { StoreProductRow } from "../model/products";
import { StoreExportDialog } from "./export-dialog";
import { OverlapsDialog } from "./overlaps-dialog";
import { ProductSheet } from "./product-sheet";

/** The sheets and dialogs above the market: one product, the overlaps and the marked-up export. */
export function CatalogOverlays({
  selectedRow,
  markup,
  allRows,
  rows,
  selectedRows,
  overlapsOpen,
  exportOpen,
  onCloseProduct,
  onOverlapsOpenChange,
  onExportOpenChange,
  onOpenProduct,
}: {
  selectedRow: StoreProductRow | null;
  markup: StoreMarkup;
  allRows: StoreProductRow[];
  rows: StoreProductRow[];
  selectedRows: StoreProductRow[];
  overlapsOpen: boolean;
  exportOpen: boolean;
  onCloseProduct: () => void;
  onOverlapsOpenChange: (open: boolean) => void;
  onExportOpenChange: (open: boolean) => void;
  onOpenProduct: (row: StoreProductRow) => void;
}) {
  return (
    <>
      <ProductSheet row={selectedRow} markup={markup} onClose={onCloseProduct} />
      <OverlapsDialog
        open={overlapsOpen}
        onOpenChange={onOverlapsOpenChange}
        rows={rows}
        onOpen={onOpenProduct}
      />
      <StoreExportDialog
        open={exportOpen}
        onOpenChange={onExportOpenChange}
        all={allRows}
        filtered={rows}
        selectedRows={selectedRows}
        markup={markup}
      />
    </>
  );
}
