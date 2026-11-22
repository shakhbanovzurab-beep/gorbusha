"use client";

import { useState } from "react";

import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { PriceList, Supplier } from "@/features/prices/domain/contracts";

import { useMarkupStore } from "../model/markup-store";
import { CatalogBulkBar } from "./catalog-bulk-bar";
import { CatalogCards } from "./catalog-cards";
import { CatalogEmpty, CatalogNoMatches } from "./catalog-empty";
import { CatalogOverlays } from "./catalog-overlays";
import { CatalogTable } from "./catalog-table";
import { CatalogToolbar } from "./catalog-toolbar";
import { type ColumnKey, DEFAULT_COLUMNS } from "./columns";
import { useCatalogFilters } from "./use-catalog-filters";

interface CatalogTabProps {
  rows: CatalogRow[];
  suppliers: Supplier[];
  priceLists: PriceList[];
  focusListId: string | null;
  onUpload: () => void;
}

/** The catalogue: filters, saved views, a table with supplier offers, bulk markup and export. */
export function CatalogTab({ rows, suppliers, priceLists, focusListId, onUpload }: CatalogTabProps) {
  const overrides = useMarkupStore((state) => state.overrides);
  const setOverrides = useMarkupStore((state) => state.setOverrides);
  const setOverride = useMarkupStore((state) => state.setOverride);
  const clearOverride = useMarkupStore((state) => state.clearOverride);
  const catalog = useCatalogFilters(rows, focusListId);

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [columns, setColumns] = useState<Record<ColumnKey, boolean>>(DEFAULT_COLUMNS);
  const [sheetKey, setSheetKey] = useState<string | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportSelected, setExportSelected] = useState(false);
  const [applyOpen, setApplyOpen] = useState(false);
  const [saveViewOpen, setSaveViewOpen] = useState(false);

  const selectedRows = rows.filter((row) => selected.has(row.product.key));
  const sheetRow = sheetKey ? (rows.find((row) => row.product.key === sheetKey) ?? null) : null;
  const allSelected = catalog.visible.length > 0 && catalog.visible.every((row) => selected.has(row.product.key));

  const toggle = (key: string, checked: boolean) =>
    setSelected((previous) => {
      const next = new Set(previous);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });
  const toggleAll = (checked: boolean) =>
    setSelected((previous) => {
      const next = new Set(previous);
      for (const row of catalog.visible) {
        if (checked) next.add(row.product.key);
        else next.delete(row.product.key);
      }
      return next;
    });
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
        suppliers={suppliers}
        priceLists={priceLists}
        views={catalog.views}
        activeViewId={catalog.activeViewId}
        onViewChange={catalog.applyView}
        onSaveView={() => setSaveViewOpen(true)}
        onDeleteView={catalog.deleteView}
        columns={columns}
        onColumnsChange={setColumns}
        onExport={() => openExport(false)}
        onResetFilters={catalog.resetFilters}
      />

      {selected.size > 0 ? (
        <CatalogBulkBar
          count={selected.size}
          onMarkup={() => setApplyOpen(true)}
          onExport={() => openExport(true)}
          onClear={() => setSelected(new Set())}
        />
      ) : null}

      {catalog.filtered.length === 0 ? (
        <CatalogNoMatches onReset={catalog.resetFilters} />
      ) : (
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
      )}

      {catalog.hasMore ? (
        <div className="flex justify-center">
          <Button type="button" variant="outline" size="sm" onClick={catalog.showMore}>
            Показать ещё
          </Button>
        </div>
      ) : null}

      <CatalogOverlays
        sheetRow={sheetRow}
        override={sheetKey ? (overrides[sheetKey] ?? null) : null}
        onCloseSheet={() => setSheetKey(null)}
        onOverride={(markup) => {
          if (!sheetKey) return;
          setOverride(sheetKey, markup);
          toast.success("Индивидуальная наценка сохранена");
        }}
        onClearOverride={() => {
          if (!sheetKey) return;
          clearOverride(sheetKey);
          toast.success("Индивидуальная наценка снята");
        }}
        exportOpen={exportOpen}
        onExportOpenChange={setExportOpen}
        exportSelected={exportSelected}
        all={rows}
        filtered={catalog.filtered}
        selectedRows={selectedRows}
        applyOpen={applyOpen}
        onApplyOpenChange={setApplyOpen}
        selectedCount={selected.size}
        onApply={(markup) => {
          setOverrides([...selected], markup);
          toast.success(`Наценка применена: ${selected.size}`);
          setSelected(new Set());
        }}
        saveViewOpen={saveViewOpen}
        onSaveViewOpenChange={setSaveViewOpen}
        onSaveView={(name) => {
          catalog.saveView(name);
          toast.success("Представление сохранено");
        }}
      />
    </div>
  );
}
