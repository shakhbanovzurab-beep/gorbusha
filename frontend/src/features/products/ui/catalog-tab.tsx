"use client";

import { useState } from "react";

import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { PriceList, Supplier } from "@/features/prices/domain/contracts";

import { updateCatalogProduct } from "../model/catalog-api";
import { clearProductOverride, setBulkOverrides, setProductOverride } from "../model/markup-api";
import { CatalogBulkBar } from "./catalog-bulk-bar";
import { CatalogExcel } from "./catalog-excel";
import { CatalogOverlaps } from "./catalog-overlaps";
import { CatalogCards } from "./catalog-cards";
import { CatalogEmpty, CatalogNoMatches } from "./catalog-empty";
import { CatalogOverlays } from "./catalog-overlays";
import { CatalogTable } from "./catalog-table";
import { type CatalogMode, CatalogToolbar } from "./catalog-toolbar";
import { type ColumnKey, DEFAULT_COLUMNS } from "./columns";
import { useCatalogFilters } from "./use-catalog-filters";
import { useCatalogSelection } from "./use-catalog-selection";

interface CatalogTabProps {
  rows: CatalogRow[];
  suppliers: Supplier[];
  priceLists: PriceList[];
  focusListId: string | null;
  onUpload: () => void;
  onRefresh: () => Promise<void>;
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}

/** The catalogue: filters, saved views, a table with supplier offers, bulk markup and export. */
export function CatalogTab({
  rows,
  suppliers,
  priceLists,
  focusListId,
  onUpload,
  onRefresh,
  onRowUpdated,
}: CatalogTabProps) {
  const catalog = useCatalogFilters(rows, focusListId);
  const { selected, allSelected, toggle, toggleAll, clear } = useCatalogSelection(catalog.visible);

  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [mode, setMode] = useState<CatalogMode>(() => readMode());
  const changeMode = (next: CatalogMode) => {
    setMode(next);
    try {
      localStorage.setItem(MODE_KEY, next);
    } catch {
      // Приватный режим: вид просто не запомнится.
    }
  };
  const [columns, setColumns] = useState<Record<ColumnKey, boolean>>(DEFAULT_COLUMNS);
  const [sheetKey, setSheetKey] = useState<string | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportSelected, setExportSelected] = useState(false);
  const [applyOpen, setApplyOpen] = useState(false);
  const [saveViewOpen, setSaveViewOpen] = useState(false);
  const [overlapsOpen, setOverlapsOpen] = useState(false);

  const selectedRows = rows.filter((row) => selected.has(row.product.key));
  const sheetRow = sheetKey ? (rows.find((row) => row.product.key === sheetKey) ?? null) : null;
  const sheetOverride =
    sheetRow?.markup.source === "product" ? { kind: sheetRow.markup.kind, value: sheetRow.markup.value } : null;

  const preferOffer = (key: string, priceListId: string | null, placeKey: string) => {
    void updateCatalogProduct(key, {
      preferredPriceListId: priceListId,
      preferredPlace: priceListId ? placeKey : null,
    })
      .then((row) => onRowUpdated(row, key))
      .catch(() => toast.error("Не удалось выбрать предложение для витрины"));
  };

  const openExport = (selectedOnly: boolean) => {
    setExportSelected(selectedOnly);
    setExportOpen(true);
  };

  if (rows.length === 0) return <CatalogEmpty onUpload={onUpload} />;

  let body: React.ReactNode;
  if (catalog.filtered.length === 0) body = <CatalogNoMatches onReset={catalog.resetFilters} />;
  else if (mode === "excel") body = <CatalogExcel rows={catalog.filtered} onRowUpdated={onRowUpdated} />;
  else
    body = (
      <>
        <div className="hidden md:block">
          <CatalogTable
            rows={catalog.visible}
            selected={selected}
            allSelected={allSelected}
            onToggleAll={toggleAll}
            onToggle={toggle}
            expanded={expanded}
            onExpand={(key) =>
              setExpanded((previous) => {
                const next = new Set(previous);
                if (next.has(key)) next.delete(key);
                else next.add(key);
                return next;
              })
            }
            columns={columns}
            onOpen={setSheetKey}
          />
        </div>
        <CatalogCards rows={catalog.visible} selected={selected} onToggle={toggle} onOpen={setSheetKey} />
      </>
    );

  return (
    <div className="flex flex-col gap-3">
      <CatalogToolbar
        filters={catalog.filters}
        onFiltersChange={catalog.changeFilters}
        sort={catalog.sort}
        onSortChange={catalog.changeSort}
        suppliers={suppliers}
        priceLists={priceLists}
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
        onOverlaps={() => setOverlapsOpen(true)}
        onExport={() => openExport(false)}
        onResetFilters={catalog.resetFilters}
      />

      {selected.size > 0 && mode === "table" ? (
        <CatalogBulkBar
          count={selected.size}
          onMarkup={() => setApplyOpen(true)}
          onExport={() => openExport(true)}
          onClear={clear}
        />
      ) : null}

      {body}

      {catalog.hasMore && mode === "table" ? (
        <div className="flex justify-center">
          <Button type="button" variant="outline" size="sm" onClick={catalog.showMore}>
            Показать ещё
          </Button>
        </div>
      ) : null}

      <CatalogOverlaps open={overlapsOpen} onOpenChange={setOverlapsOpen} rows={rows} onRowUpdated={onRowUpdated} />

      <CatalogOverlays
        sheetRow={sheetRow}
        override={sheetOverride}
        onCloseSheet={() => setSheetKey(null)}
        onOverride={(markup) => {
          if (!sheetKey) return;
          void setProductOverride(sheetKey, markup.kind, markup.value)
            .then((row) => {
              onRowUpdated(row, sheetKey);
              toast.success("Индивидуальная наценка сохранена");
            })
            .catch(() => toast.error("Не удалось сохранить наценку"));
        }}
        onClearOverride={() => {
          if (!sheetKey) return;
          void clearProductOverride(sheetKey)
            .then((row) => {
              onRowUpdated(row, sheetKey);
              toast.success("Индивидуальная наценка снята");
            })
            .catch(() => toast.error("Не удалось снять наценку"));
        }}
        onPrefer={(priceListId, placeKey) => {
          if (sheetKey) preferOffer(sheetKey, priceListId, placeKey);
        }}
        exportOpen={exportOpen}
        onExportOpenChange={setExportOpen}
        exportSelected={exportSelected}
        all={rows}
        filtered={catalog.filtered}
        selectedRows={selectedRows}
        filters={catalog.filters}
        sort={catalog.sort}
        applyOpen={applyOpen}
        onApplyOpenChange={setApplyOpen}
        selectedCount={selected.size}
        onApply={(markup) => {
          const keys = [...selected];
          void setBulkOverrides(keys, markup.kind, markup.value)
            .then(() => {
              toast.success(`Наценка применена: ${keys.length}`);
              clear();
              return onRefresh();
            })
            .catch(() => toast.error("Не удалось применить наценку"));
        }}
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

const MODE_KEY = "catalog:mode";

/** The catalogue's view the person left it in; the table unless they chose the sheet. */
function readMode(): CatalogMode {
  try {
    return localStorage.getItem(MODE_KEY) === "excel" ? "excel" : "table";
  } catch {
    return "table";
  }
}
