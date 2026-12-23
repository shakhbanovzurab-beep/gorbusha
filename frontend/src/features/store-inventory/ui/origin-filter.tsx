import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { ORIGIN_FILTERS, type OriginFilter } from "../domain/supply";

/** Свои товары, товары поставщиков или всё вместе; показывается, пока трансляция включена. */
export function OriginSelect({ value, onChange }: { value: OriginFilter; onChange: (value: OriginFilter) => void }) {
  return (
    <Select value={value} onValueChange={(next) => onChange(next as OriginFilter)}>
      <SelectTrigger className="w-40" aria-label="Источник товара">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {ORIGIN_FILTERS.map((item) => (
          <SelectItem key={item.key} value={item.key}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
