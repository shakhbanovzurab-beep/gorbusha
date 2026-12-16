import { Button } from "@/components/ui/button";
import { useIsMobile } from "@/hooks/use-mobile";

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
  onShowMore: () => void;
}

/** The catalogue results: responsive table/cards and the next page of rows. */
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
  onShowMore,
}: ProductsResultsProps) {
  // На узком экране таблицу не монтируем: виртуальная таблица в скрытой вёрстке измеряет строки
  // нулевой высоты и раскрывает весь список до отказа React.
  const mobile = useIsMobile();

  if (mobile) {
    return (
      <>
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
              Показать ещё
            </Button>
          </div>
        ) : null}
      </>
    );
  }

  return (
    <ProductsTable
      rows={visible}
      selected={selected}
      allSelected={allSelected}
      quantities={quantities}
      onToggle={onToggle}
      onToggleAll={onToggleAll}
      onQuantity={onQuantity}
      onAdd={onAdd}
      onOpen={onOpen}
    />
  );
}
