import { Download, EllipsisVertical, FileSpreadsheet, ListFilter, Search, Table2, Upload } from "lucide-react";

import { SortSelect } from "@/components/sort-select";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { CatalogFilters, CatalogSort } from "@/features/prices/domain/catalog-view";
import type { Supplier } from "@/features/prices/domain/contracts";

import type { SavedView } from "../model/views-store";
import { ActiveFilters } from "./active-filters";
import { CatalogFiltersPanel } from "./catalog-filters";
import { CatalogViewsMenu } from "./catalog-views-menu";
import type { ColumnKey } from "./columns";
import { ColumnsMenu } from "./columns-menu";
import { SORT_LABELS } from "./format";

export type CatalogMode = "table" | "excel";

interface CatalogToolbarProps {
  filters: CatalogFilters;
  onFiltersChange: (filters: CatalogFilters) => void;
  sort: CatalogSort;
  onSortChange: (sort: CatalogSort) => void;
  suppliers: Supplier[];
  views: SavedView[];
  activeViewId: string | null;
  onViewChange: (id: string) => void;
  onCustomView: () => void;
  onSaveView: () => void;
  onDeleteView: (id: string) => void;
  columns: Record<ColumnKey, boolean>;
  onColumnsChange: (columns: Record<ColumnKey, boolean>) => void;
  mode: CatalogMode;
  onModeChange: (mode: CatalogMode) => void;
  onImport: () => void;
  onExport: () => void;
  onResetFilters: () => void;
}

/** Search, saved views, filters, sorting, columns and export — the working strip above the catalogue. */
export function CatalogToolbar({
  filters,
  onFiltersChange,
  sort,
  onSortChange,
  suppliers,
  views,
  activeViewId,
  onViewChange,
  onCustomView,
  onSaveView,
  onDeleteView,
  columns,
  onColumnsChange,
  mode,
  onModeChange,
  onImport,
  onExport,
  onResetFilters,
}: CatalogToolbarProps) {
  const activeFilters =
    (filters.categories.length > 0 ? 1 : 0) +
    (filters.suppliers.length > 0 ? 1 : 0) +
    (filters.stock !== "all" ? 1 : 0) +
    (filters.minPrice !== null || filters.maxPrice !== null ? 1 : 0) +
    (filters.minOffers > 1 ? 1 : 0) +
    (filters.priceListId !== null ? 1 : 0);

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={filters.query}
            onChange={(event) => onFiltersChange({ ...filters, query: event.target.value })}
            placeholder="Поиск по товару, артикулу или поставщику"
            aria-label="Поиск по товару, артикулу или поставщику"
            className="ps-8"
          />
        </div>

        <CatalogViewsMenu
          views={views}
          activeViewId={activeViewId}
          onViewChange={onViewChange}
          onCustomView={onCustomView}
          onSaveView={onSaveView}
          onDeleteView={onDeleteView}
        />

        <SortSelect value={sort} onChange={onSortChange} options={SORT_LABELS} className="w-52" />

        <Popover>
          <PopoverTrigger asChild>
            <Button type="button" variant="outline" size="sm">
              <ListFilter />
              Фильтры
              {activeFilters > 0 ? <Badge variant="secondary">{activeFilters}</Badge> : null}
            </Button>
          </PopoverTrigger>
          <PopoverContent align="start" className="w-auto p-0">
            <CatalogFiltersPanel
              filters={filters}
              onChange={onFiltersChange}
              suppliers={suppliers}
              onReset={onResetFilters}
            />
          </PopoverContent>
        </Popover>

        {mode === "table" ? <ColumnsMenu columns={columns} onChange={onColumnsChange} /> : null}

        <fieldset className="flex items-center rounded-lg border p-0.5">
          <legend className="sr-only">Вид каталога</legend>
          {[
            { value: "table" as const, label: "Таблица", icon: Table2 },
            { value: "excel" as const, label: "Excel", icon: FileSpreadsheet },
          ].map(({ value, label, icon: Icon }) => (
            <button
              key={value}
              type="button"
              onClick={() => onModeChange(value)}
              aria-pressed={mode === value}
              className={
                mode === value
                  ? "flex items-center gap-1.5 rounded-md bg-background px-2.5 py-1 font-medium text-sm shadow-xs"
                  : "flex items-center gap-1.5 rounded-md px-2.5 py-1 text-muted-foreground text-sm hover:text-foreground"
              }
            >
              <Icon className="size-4" aria-hidden="true" />
              {label}
            </button>
          ))}
        </fieldset>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button type="button" variant="outline" size="icon-sm" aria-label="Ещё действия с каталогом">
              <EllipsisVertical />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-44">
            <DropdownMenuItem onSelect={onImport}>
              <Upload />
              Импорт
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={onExport}>
              <Download />
              Экспорт
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {activeFilters > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <ActiveFilters
            filters={filters}
            onChange={onFiltersChange}
            onReset={onResetFilters}
            suppliers={suppliers}
          />
        </div>
      ) : null}
    </div>
  );
}
