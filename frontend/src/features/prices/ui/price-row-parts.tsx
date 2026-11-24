import { FileSearch, FileSpreadsheet, MoreHorizontal, RefreshCw, Trash2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";

import type { PriceList } from "../domain/contracts";

export type PriceRowActions = {
  onOpen: (priceList: PriceList) => void;
  onReplace: (priceList: PriceList) => void;
  onDelete: (priceList: PriceList) => void;
};

/** Open, replace or delete one price list; the same menu serves the table and the narrow-screen cards. */
export function RowMenu({ priceList, onOpen, onReplace, onDelete }: { priceList: PriceList } & PriceRowActions) {
  const t = useTranslations("prices");
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={t("table.actions")}>
          <MoreHorizontal />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => onOpen(priceList)}>
          <FileSearch />
          {t("table.open")}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => onReplace(priceList)}>
          <RefreshCw />
          {t("table.replace")}
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={() => onDelete(priceList)}>
          <Trash2 />
          {t("table.delete")}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function FileIcon() {
  return (
    <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted">
      <FileSpreadsheet className="size-4 text-muted-foreground" aria-hidden="true" />
    </span>
  );
}
