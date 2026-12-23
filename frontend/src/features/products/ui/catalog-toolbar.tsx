import { Download, EllipsisVertical, FileSpreadsheet, ListFilter, Table2, Upload } from "lucide-react";

import { SegmentedControl, type SegmentedOption } from "@/components/segmented-control";
import { SortSelect } from "@/components/sort-select";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { CatalogFilters, CatalogSort } from "@/features/prices/domain/catalog-view";

import { SORT_LABELS } from "../model/format";
import type { SavedView } from "../model/views-api";
import { ActiveFilters } from "./active-filters";
import { CatalogFiltersPanel } from "./catalog-filters";
import { CatalogViewsMenu } from "./catalog-views-menu";
import type { ColumnKey } from "./columns";
import { ColumnsMenu } from "./columns-menu";

export type CatalogMode = "table" | "excel";

const MODES: SegmentedOption<CatalogMode>[] = [
  { key: "table", label: "Таблица", icon: Table2 },
  { key: "excel", label: "Excel", icon: FileSpreadsheet },
];

interface CatalogToolbarProps {
  filters: CatalogFilters;
  onFiltersChange: (filters: CatalogFilters) => void;
  sort: CatalogSort;
  onSortChange: (sort: CatalogSort) => void;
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
    (filters.stock !== "all" ? 1 : 0) +
    (filters.minPrice !== null || filters.maxPrice !== null ? 1 : 0) +
    (filters.minOffers > 1 ? 1 : 0) +
    (filters.priceListId !== null ? 1 : 0);

  return (
    <div className="flex flex-col gap-2">
      <Toolbar>
        <ToolbarSearch
          value={filters.query}
          onChange={(query) => onFiltersChange({ ...filters, query })}
          label="Поиск по товару, бренду или артикулу"
        />

        <ToolbarStrip>
          <SortSelect value={sort} onChange={onSortChange} options={SORT_LABELS} className="w-52" />

          <CatalogViewsMenu
            views={views}
            activeViewId={activeViewId}
            onViewChange={onViewChange}
            onCustomView={onCustomView}
            onSaveView={onSaveView}
            onDeleteView={onDeleteView}
          />

          <Popover>
            <PopoverTrigger asChild>
              <Button type="button" variant="outline" size="sm">
                <ListFilter />
                Фильтры
                {activeFilters > 0 ? <Badge variant="secondary">{activeFilters}</Badge> : null}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" collisionPadding={16} className="w-auto p-0">
              <CatalogFiltersPanel filters={filters} onChange={onFiltersChange} onReset={onResetFilters} />
            </PopoverContent>
          </Popover>

          {mode === "table" ? <ColumnsMenu columns={columns} onChange={onColumnsChange} /> : null}

          <SegmentedControl label="Вид каталога" value={mode} onChange={onModeChange} options={MODES} />
        </ToolbarStrip>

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
      </Toolbar>

      {activeFilters > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <ActiveFilters filters={filters} onChange={onFiltersChange} onReset={onResetFilters} />
        </div>
      ) : null}
    </div>
  );
}
