import { Columns3 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import {
  DropdownMenuCheckboxItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu-items";

import { COLUMN_LABELS, COLUMN_ORDER, type ColumnKey } from "./columns";

/** Which catalogue columns to show; the product name and the best price always stay. */
export function ColumnsMenu({
  columns,
  onChange,
}: {
  columns: Record<ColumnKey, boolean>;
  onChange: (columns: Record<ColumnKey, boolean>) => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="outline" size="sm">
          <Columns3 />
          Колонки
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        <DropdownMenuLabel>Показать</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {COLUMN_ORDER.map((key) => (
          <DropdownMenuCheckboxItem
            key={key}
            checked={columns[key]}
            onCheckedChange={(checked) => onChange({ ...columns, [key]: checked === true })}
            onSelect={(event) => event.preventDefault()}
          >
            {COLUMN_LABELS[key]}
          </DropdownMenuCheckboxItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
