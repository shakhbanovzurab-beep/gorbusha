import { Download, Percent, X } from "lucide-react";

import { Button } from "@/components/ui/button";

/** The bar that appears over the table when rows are selected: markup, export, clear. */
export function CatalogBulkBar({
  count,
  onMarkup,
  onExport,
  onClear,
}: {
  count: number;
  onMarkup: () => void;
  onExport: () => void;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-muted/40 px-3 py-2">
      <span className="font-medium text-sm">Выбрано: {count}</span>
      <Button type="button" size="sm" variant="outline" onClick={onMarkup}>
        <Percent />
        Наценка
      </Button>
      <Button type="button" size="sm" variant="outline" onClick={onExport}>
        <Download />
        Экспорт
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={onClear}>
        <X />
        Снять выбор
      </Button>
    </div>
  );
}
