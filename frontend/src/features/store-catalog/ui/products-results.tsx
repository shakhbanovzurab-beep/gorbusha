import { Button } from "@/components/ui/button";
import { integer } from "@/features/store-portal/domain/format";

import type { StoreProductRow } from "../model/products";
import { ProductsCards } from "./products-cards";
import { ProductsTable } from "./products-table";

interface ProductsResultsProps {
  visible: StoreProductRow[];
  shown: StoreProductRow[];
  selected: Set<string>;
  allSelected: boolean;
  quantities: Record<string, number>;
  onToggle: (key: string, checked: boolean) => void;
  onToggleAll: (checked: boolean) => void;
  onQuantity: (key: string, quantity: number) => void;
  onAdd: (row: StoreProductRow, quantity: number) => void;
  onOpen: (row: StoreProductRow) => void;
  onSelectAll: () => void;
  onClearSelection: () => void;
  onShowMore: () => void;
}

/** The catalogue results: selection summary, responsive table/cards and the next page of rows. */
export function ProductsResults({
  visible,
  shown,
  selected,
  allSelected,
  quantities,
  onToggle,
  onToggleAll,
  onQuantity,
  onAdd,
  onOpen,
  onSelectAll,
  onClearSelection,
  onShowMore,
}: ProductsResultsProps) {
  const more = Math.min(80, visible.length - shown.length);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 text-muted-foreground text-xs">
        <span>
          Показано {integer(shown.length)} из {integer(visible.length)}
        </span>
        <div className="flex items-center gap-1">
          {selected.size < visible.length ? (
            <Button type="button" variant="ghost" size="sm" onClick={onSelectAll}>
              Выбрать все {integer(visible.length)}
            </Button>
          ) : null}
          {selected.size > 0 ? (
            <Button type="button" variant="ghost" size="sm" onClick={onClearSelection}>
              Снять выбор
            </Button>
          ) : null}
        </div>
      </div>

      <div className="hidden md:block">
        <ProductsTable
          rows={shown}
          selected={selected}
          allSelected={allSelected}
          quantities={quantities}
          onToggle={onToggle}
          onToggleAll={onToggleAll}
          onQuantity={onQuantity}
          onAdd={onAdd}
          onOpen={onOpen}
        />
      </div>
      <ProductsCards
        rows={shown}
        selected={selected}
        quantities={quantities}
        onToggle={onToggle}
        onQuantity={onQuantity}
        onAdd={onAdd}
        onOpen={onOpen}
      />

      {visible.length > shown.length ? (
        <div className="flex justify-center">
          <Button type="button" variant="outline" size="sm" onClick={onShowMore}>
            Показать ещё {integer(more)}
          </Button>
        </div>
      ) : null}
    </>
  );
}
