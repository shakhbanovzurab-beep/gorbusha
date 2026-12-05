import { X } from "lucide-react";

import type { CatalogFilters } from "@/features/prices/domain/catalog-view";
import type { Supplier } from "@/features/prices/domain/contracts";
import { usePricesStore } from "@/features/prices/model/prices-store";

import { CATEGORY_LABELS, integer, money } from "./format";

interface ActiveFiltersProps {
  filters: CatalogFilters;
  onChange: (filters: CatalogFilters) => void;
  onReset: () => void;
  suppliers: Supplier[];
}

/** The filters currently applied, each removable, so the table never hides rows for an unseen reason. */
export function ActiveFilters({ filters, onChange, onReset, suppliers }: ActiveFiltersProps) {
  const priceLists = usePricesStore((state) => state.priceLists);
  const chips: { key: string; label: string; remove: () => void }[] = [];
  const supplierNames = new Map(suppliers.map((supplier) => [supplier.id, supplier.name]));
  const list = priceLists.find((item) => item.id === filters.priceListId);
  if (list)
    chips.push({ key: "list", label: list.file_name, remove: () => onChange({ ...filters, priceListId: null }) });
  for (const category of filters.categories)
    chips.push({
      key: `cat-${category}`,
      label: CATEGORY_LABELS[category as keyof typeof CATEGORY_LABELS],
      remove: () => onChange({ ...filters, categories: filters.categories.filter((item) => item !== category) }),
    });
  for (const id of filters.suppliers)
    chips.push({
      key: `sup-${id}`,
      label: supplierNames.get(id) ?? id,
      remove: () => onChange({ ...filters, suppliers: filters.suppliers.filter((item) => item !== id) }),
    });
  if (filters.stock !== "all")
    chips.push({
      key: "stock",
      label: filters.stock === "in" ? "В наличии" : "Без остатка",
      remove: () => onChange({ ...filters, stock: "all" }),
    });
  if (filters.minPrice !== null || filters.maxPrice !== null)
    chips.push({
      key: "price",
      label: `${filters.minPrice !== null ? money(filters.minPrice) : "…"} — ${filters.maxPrice !== null ? money(filters.maxPrice) : "…"}`,
      remove: () => onChange({ ...filters, minPrice: null, maxPrice: null }),
    });
  if (filters.minOffers > 1)
    chips.push({
      key: "offers",
      label: `от ${integer(filters.minOffers)} предложений`,
      remove: () => onChange({ ...filters, minOffers: 1 }),
    });

  if (chips.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {chips.map((chip) => (
        <span
          key={chip.key}
          className="inline-flex items-center gap-1 rounded-md border bg-background px-2 py-1 text-xs"
        >
          {chip.label}
          <button type="button" onClick={chip.remove} aria-label={`Убрать фильтр ${chip.label}`}>
            <X className="size-3" />
          </button>
        </span>
      ))}
      <button type="button" onClick={onReset} className="ml-1 text-muted-foreground text-xs hover:text-foreground">
        Сбросить
      </button>
    </div>
  );
}
