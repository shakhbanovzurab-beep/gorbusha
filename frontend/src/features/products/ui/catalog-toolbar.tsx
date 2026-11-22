import { BookmarkPlus, Download, ListFilter, Search, Trash2 } from "lucide-react";

import { SortSelect } from "@/components/sort-select";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { CatalogFilters, CatalogSort } from "@/features/prices/domain/catalog-view";
import type { PriceList, Supplier } from "@/features/prices/domain/contracts";

import type { SavedView } from "../model/views-store";
import { ActiveFilters } from "./active-filters";
import { CatalogFiltersPanel } from "./catalog-filters";
import type { ColumnKey } from "./columns";
import { ColumnsMenu } from "./columns-menu";
import { integer, SORT_LABELS } from "./format";

interface CatalogToolbarProps {
  filters: CatalogFilters;
  onFiltersChange: (filters: CatalogFilters) => void;
  sort: CatalogSort;
  onSortChange: (sort: CatalogSort) => void;
  suppliers: Supplier[];
  priceLists: PriceList[];
  views: SavedView[];
  activeViewId: string | null;
  onViewChange: (id: string) => void;
  onSaveView: () => void;
  onDeleteView: (id: string) => void;
  columns: Record<ColumnKey, boolean>;
  onColumnsChange: (columns: Record<ColumnKey, boolean>) => void;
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
  priceLists,
  views,
  activeViewId,
  onViewChange,
  onSaveView,
  onDeleteView,
  columns,
  onColumnsChange,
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
  const currentView = views.find((view) => view.id === activeViewId);
  const canDelete = currentView !== undefined && !currentView.system;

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

        <div className="flex items-center gap-1">
          <Select value={activeViewId ?? "custom"} onValueChange={(value) => value !== "custom" && onViewChange(value)}>
            <SelectTrigger className="w-52" aria-label="Сохранённые представления">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="custom">Свои фильтры</SelectItem>
                {views.map((view) => (
                  <SelectItem key={view.id} value={view.id}>
                    {view.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            aria-label="Сохранить представление"
            onClick={onSaveView}
          >
            <BookmarkPlus />
          </Button>
          {canDelete ? (
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Удалить представление"
              onClick={() => onDeleteView(currentView.id)}
            >
              <Trash2 />
            </Button>
          ) : null}
        </div>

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
              priceLists={priceLists}
              onReset={onResetFilters}
            />
          </PopoverContent>
        </Popover>

        <ColumnsMenu columns={columns} onChange={onColumnsChange} />

        <Button type="button" variant="outline" size="sm" onClick={onExport}>
          <Download />
          Экспорт
        </Button>
      </div>

      {activeFilters > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <ActiveFilters
            filters={filters}
            onChange={onFiltersChange}
            onReset={onResetFilters}
            suppliers={suppliers}
            priceLists={priceLists}
          />
        </div>
      ) : null}
    </div>
  );
}
