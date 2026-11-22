"use client";

import { Dialog, DialogContent } from "@/components/ui/dialog";
import type { CatalogRow } from "@/features/prices/domain/catalog-view";

import { ExportForm, type ExportScope } from "./export-form";

interface ExportDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  all: CatalogRow[];
  filtered: CatalogRow[];
  selected: CatalogRow[];
  initialScope?: ExportScope;
}

/** Chooses what to export, in which fields and in which file; the file is built in the browser. */
export function ExportDialog({ open, onOpenChange, all, filtered, selected, initialScope }: ExportDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <ExportForm
          all={all}
          filtered={filtered}
          selected={selected}
          initialScope={initialScope}
          onClose={() => onOpenChange(false)}
        />
      </DialogContent>
    </Dialog>
  );
}
