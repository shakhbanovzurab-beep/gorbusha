import { Button } from "@/components/ui/button";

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
  return (
    <>
      <div className="hidden md:block">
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
        <div className="flex justify-center md:hidden">
          <Button type="button" variant="outline" size="sm" onClick={onShowMore}>
            Показать ещё
          </Button>
        </div>
      ) : null}
    </>
  );
}
