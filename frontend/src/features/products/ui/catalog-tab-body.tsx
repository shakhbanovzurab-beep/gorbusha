import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import type { Supplier } from "@/features/prices/domain/contracts";

import { CatalogCards } from "./catalog-cards";
import { CatalogNoMatches } from "./catalog-empty";
import { CatalogExcel } from "./catalog-excel";
import { CatalogTable } from "./catalog-table";
import type { CatalogMode } from "./catalog-toolbar";
import type { ColumnKey } from "./columns";

/** The catalogue body: the sheet, the table with cards for narrow screens, or a no-matches state. */
export function CatalogTabBody({
  filtered,
  visible,
  mode,
  suppliers,
  selected,
  allSelected,
  onToggleAll,
  onToggle,
  expanded,
  onExpand,
  columns,
  onOpen,
  onResetFilters,
  onRowUpdated,
}: {
  filtered: CatalogRow[];
  visible: CatalogRow[];
  mode: CatalogMode;
  suppliers: Supplier[];
  selected: Set<string>;
  allSelected: boolean;
  onToggleAll: (checked: boolean) => void;
  onToggle: (key: string, checked: boolean) => void;
  expanded: Set<string>;
  onExpand: (key: string) => void;
  columns: Record<ColumnKey, boolean>;
  onOpen: (key: string) => void;
  onResetFilters: () => void;
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}) {
  if (filtered.length === 0) return <CatalogNoMatches onReset={onResetFilters} />;
  if (mode === "excel") return <CatalogExcel rows={filtered} suppliers={suppliers} onRowUpdated={onRowUpdated} />;
  return (
    <>
      <div className="hidden md:block">
        <CatalogTable
          rows={visible}
          selected={selected}
          allSelected={allSelected}
          onToggleAll={onToggleAll}
          onToggle={onToggle}
          expanded={expanded}
          onExpand={onExpand}
          columns={columns}
          onOpen={onOpen}
        />
      </div>
      <CatalogCards rows={visible} selected={selected} onToggle={onToggle} onOpen={onOpen} />
    </>
  );
}
