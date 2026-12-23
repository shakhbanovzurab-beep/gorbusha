"use client";

import { Dialog, DialogContent } from "@/components/ui/dialog";
import type { CatalogFilters, CatalogRow, CatalogSort } from "@/features/prices/domain/catalog-view";

import type { ExportScope } from "../model/exports-api";
import { ExportForm } from "./export-form";

interface ExportDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  all: CatalogRow[];
  filtered: CatalogRow[];
  selected: CatalogRow[];
  filters: CatalogFilters;
  sort: CatalogSort;
  initialScope?: ExportScope;
}

/** Chooses what to export, in which fields and in which file; the server builds the file. */
export function ExportDialog({
  open,
  onOpenChange,
  all,
  filtered,
  selected,
  filters,
  sort,
  initialScope,
}: ExportDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <ExportForm
          all={all}
          filtered={filtered}
          selected={selected}
          filters={filters}
          sort={sort}
          initialScope={initialScope}
          onClose={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}
