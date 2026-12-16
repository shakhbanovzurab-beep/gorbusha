import type { CatalogRow } from "@/features/prices/domain/catalog-view";
import { useIsMobile } from "@/hooks/use-mobile";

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
  selected,
  allSelected,
  onToggleAll,
  onToggle,
  columns,
  onOpen,
  onResetFilters,
  onRowUpdated,
}: {
  filtered: CatalogRow[];
  visible: CatalogRow[];
  mode: CatalogMode;
  selected: Set<string>;
  allSelected: boolean;
  onToggleAll: (checked: boolean) => void;
  onToggle: (key: string, checked: boolean) => void;
  columns: Record<ColumnKey, boolean>;
  onOpen: (key: string) => void;
  onResetFilters: () => void;
  onRowUpdated: (row: CatalogRow, previousKey?: string) => void;
}) {
  // На узком экране таблицу не монтируем: скрытая виртуальная таблица измеряет строки нулевой
  // высоты, раскрывает весь список и упирается в лимит вложенных обновлений React.
  const mobile = useIsMobile();
  if (filtered.length === 0) return <CatalogNoMatches onReset={onResetFilters} />;
  if (mode === "excel") return <CatalogExcel rows={filtered} onRowUpdated={onRowUpdated} />;
  if (mobile) return <CatalogCards rows={visible} selected={selected} onToggle={onToggle} onOpen={onOpen} />;
  return (
    <CatalogTable
      rows={filtered}
      selected={selected}
      allSelected={allSelected}
      onToggleAll={onToggleAll}
      onToggle={onToggle}
      columns={columns}
      onOpen={onOpen}
    />
  );
}
