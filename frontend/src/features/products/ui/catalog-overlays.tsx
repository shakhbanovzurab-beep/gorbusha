import type { CatalogFilters, CatalogRow, CatalogSort } from "@/features/prices/domain/catalog-view";

import { ExportDialog } from "./export-dialog";
import { ProductSheet } from "./product-sheet";
import { SaveViewDialog } from "./save-view-dialog";

interface CatalogOverlaysProps {
  sheetRow: CatalogRow | null;
  onCloseSheet: () => void;
  onPrefer: (priceListId: string | null, country: string) => void;
  exportOpen: boolean;
  onExportOpenChange: (open: boolean) => void;
  exportSelected: boolean;
  all: CatalogRow[];
  filtered: CatalogRow[];
  selectedRows: CatalogRow[];
  filters: CatalogFilters;
  sort: CatalogSort;
  saveViewOpen: boolean;
  onSaveViewOpenChange: (open: boolean) => void;
  onSaveView: (name: string) => void;
}

/** The sheets and dialogs the catalogue opens: product, export and saving a view. */
export function CatalogOverlays({
  sheetRow,
  onCloseSheet,
  onPrefer,
  exportOpen,
  onExportOpenChange,
  exportSelected,
  all,
  filtered,
  selectedRows,
  filters,
  sort,
  saveViewOpen,
  onSaveViewOpenChange,
  onSaveView,
}: CatalogOverlaysProps) {
  return (
    <>
      <ProductSheet row={sheetRow} onClose={onCloseSheet} onPrefer={onPrefer} />
      <ExportDialog
        open={exportOpen}
        onOpenChange={onExportOpenChange}
        all={all}
        filtered={filtered}
        selected={selectedRows}
        filters={filters}
        sort={sort}
        initialScope={exportSelected ? "selected" : "filtered"}
      />
      <SaveViewDialog open={saveViewOpen} onOpenChange={onSaveViewOpenChange} onSave={onSaveView} />
    </>
  );
}
