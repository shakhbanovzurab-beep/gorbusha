import type { CatalogFilters, CatalogRow, CatalogSort } from "@/features/prices/domain/catalog-view";
import type { MarkupOverride } from "@/features/prices/domain/markup";

import { ApplyMarkupDialog } from "./apply-markup-dialog";
import { ExportDialog } from "./export-dialog";
import { ProductSheet } from "./product-sheet";
import { SaveViewDialog } from "./save-view-dialog";

interface CatalogOverlaysProps {
  sheetRow: CatalogRow | null;
  override: MarkupOverride | null;
  onCloseSheet: () => void;
  onOverride: (markup: MarkupOverride) => void;
  onClearOverride: () => void;
  onPrefer: (priceListId: string | null, placeKey: string, country: string) => void;
  exportOpen: boolean;
  onExportOpenChange: (open: boolean) => void;
  exportSelected: boolean;
  all: CatalogRow[];
  filtered: CatalogRow[];
  selectedRows: CatalogRow[];
  filters: CatalogFilters;
  sort: CatalogSort;
  applyOpen: boolean;
  onApplyOpenChange: (open: boolean) => void;
  selectedCount: number;
  onApply: (markup: MarkupOverride) => void;
  saveViewOpen: boolean;
  onSaveViewOpenChange: (open: boolean) => void;
  onSaveView: (name: string) => void;
}

/** The sheets and dialogs the catalogue opens: product, export, bulk markup and saving a view. */
export function CatalogOverlays({
  sheetRow,
  override,
  onCloseSheet,
  onOverride,
  onClearOverride,
  onPrefer,
  exportOpen,
  onExportOpenChange,
  exportSelected,
  all,
  filtered,
  selectedRows,
  filters,
  sort,
  applyOpen,
  onApplyOpenChange,
  selectedCount,
  onApply,
  saveViewOpen,
  onSaveViewOpenChange,
  onSaveView,
}: CatalogOverlaysProps) {
  return (
    <>
      <ProductSheet
        row={sheetRow}
        override={override}
        onClose={onCloseSheet}
        onOverride={onOverride}
        onClearOverride={onClearOverride}
        onPrefer={onPrefer}
      />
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
      <ApplyMarkupDialog open={applyOpen} count={selectedCount} onOpenChange={onApplyOpenChange} onApply={onApply} />
      <SaveViewDialog open={saveViewOpen} onOpenChange={onSaveViewOpenChange} onSave={onSaveView} />
    </>
  );
}
