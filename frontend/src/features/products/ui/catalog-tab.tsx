"use client";

import { useState } from "react";

import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { updateCatalogProduct } from "../model/catalog-api";
import { positionId, positionsOf } from "../model/catalog-positions";
import { positionCount } from "../model/format";
import { CatalogBulkBar } from "./catalog-bulk-bar";
import { CatalogEmpty } from "./catalog-empty";
import { CatalogOverlays } from "./catalog-overlays";
import { CatalogTabBody } from "./catalog-tab-body";
import { CatalogToolbar } from "./catalog-toolbar";
import { type ColumnKey, DEFAULT_COLUMNS } from "./columns";
import { useCatalogFilters } from "./use-catalog-filters";
import { useCatalogMode } from "./use-catalog-mode";
import { useCatalogSelection } from "./use-catalog-selection";

interface CatalogTabProps {
  rows: CatalogRow[];
  focusListId: string | null;
  onImport: () => void;
  onUpload: () => void;
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}

/** The catalogue: a line per position of the price lists, filters, saved views, import and export. */
export function CatalogTab({ rows, focusListId, onImport, onUpload, onRowUpdated }: CatalogTabProps) {
  const positions = positionsOf(rows);
  const catalog = useCatalogFilters(positions, focusListId);
  const { selected, allSelected, toggle, toggleAll, clear } = useCatalogSelection(catalog.filtered);
  const { mode, changeMode } = useCatalogMode();
  const [columns, setColumns] = useState<Record<ColumnKey, boolean>>(DEFAULT_COLUMNS);
  const [sheetKey, setSheetKey] = useState<string | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportSelected, setExportSelected] = useState(false);
  const [saveViewOpen, setSaveViewOpen] = useState(false);
  const selectedRows = positions.filter((row) => selected.has(positionId(row)));
  const sheetRow = sheetKey ? (rows.find((row) => row.product.key === sheetKey) ?? null) : null;
  const preferOffer = (key: string, priceListId: string | null, country: string) => {
    const current = rows.find((row) => row.product.key === key);
    const countryPreferences = { ...current?.product.countryPreferences };
    if (priceListId === null) delete countryPreferences[country];
    else countryPreferences[country] = priceListId;
    void updateCatalogProduct(key, { countryPreferences })
      .then((row) => onRowUpdated(row, key))
      .catch(() => toast.error("Не удалось выбрать предложение для витрины"));
  };
  const openExport = (selectedOnly: boolean) => {
    setExportSelected(selectedOnly);
    setExportOpen(true);
  };

  if (rows.length === 0) return <CatalogEmpty onUpload={onUpload} />;

  return (
    <div className="flex flex-col gap-3">
      <CatalogToolbar
        filters={catalog.filters}
        onFiltersChange={catalog.changeFilters}
        sort={catalog.sort}
        onSortChange={catalog.changeSort}
        views={catalog.views}
        activeViewId={catalog.activeViewId}
        onViewChange={catalog.applyView}
        onCustomView={catalog.clearView}
        onSaveView={() => setSaveViewOpen(true)}
        onDeleteView={(id) => {
          void catalog.deleteView(id).catch(() => toast.error("Не удалось удалить представление"));
        }}
        columns={columns}
        onColumnsChange={setColumns}
        mode={mode}
        onModeChange={changeMode}
        onImport={onImport}
        onExport={() => openExport(false)}
        onResetFilters={catalog.resetFilters}
      />

      <p className="text-muted-foreground text-xs tabular-nums" aria-live="polite">
        {positionCount(catalog.filtered.length)}
      </p>

      {selectedRows.length > 0 && mode === "table" ? (
        <CatalogBulkBar count={selectedRows.length} onExport={() => openExport(true)} onClear={clear} />
      ) : null}

      <CatalogTabBody
        filtered={catalog.filtered}
        visible={catalog.visible}
        mode={mode}
        selected={selected}
        allSelected={allSelected}
        onToggleAll={toggleAll}
        onToggle={toggle}
        columns={columns}
        onOpen={setSheetKey}
        onResetFilters={catalog.resetFilters}
        onRowUpdated={onRowUpdated}
      />

      {catalog.hasMore && mode === "table" ? (
        <div className="flex justify-center md:hidden">
          <Button type="button" variant="outline" size="sm" onClick={catalog.showMore}>
            Показать ещё
          </Button>
        </div>
      ) : null}

      <CatalogOverlays
        sheetRow={sheetRow}
        onCloseSheet={() => setSheetKey(null)}
        onPrefer={(priceListId, country) => {
          if (sheetKey) preferOffer(sheetKey, priceListId, country);
        }}
        exportOpen={exportOpen}
        onExportOpenChange={setExportOpen}
        exportSelected={exportSelected}
        all={positions}
        filtered={catalog.filtered}
        selectedRows={selectedRows}
        filters={catalog.filters}
        sort={catalog.sort}
        saveViewOpen={saveViewOpen}
        onSaveViewOpenChange={setSaveViewOpen}
        onSaveView={(name) => {
          void catalog
            .saveView(name)
            .then(() => toast.success("Представление сохранено"))
            .catch(() => toast.error("Не удалось сохранить представление"));
        }}
      />
    </div>
  );
}
