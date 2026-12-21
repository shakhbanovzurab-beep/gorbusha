"use client";

import { MoreVertical, Pencil, Trash2 } from "lucide-react";

import { PdfCopyLinkDropdownMenuItem, PdfOpenDropdownMenuItem } from "@/components/pdf-open-button";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import type { DocumentLinkRequest, SharedDocumentLink } from "@/lib/open-pdf";

type PdfAction = {
  load: (request: DocumentLinkRequest) => Promise<SharedDocumentLink>;
  label: string;
  /** Подпись пункта, который копирует ссылку на документ, чтобы ею поделиться. */
  copyLabel: string;
  errorMessage: string;
};

/** Карточное меню записи для сенсорных экранов: открыть, PDF при наличии и удалить. */
export function RowActionsDropdown({
  actionsLabel,
  openLabel,
  onOpen,
  pdf,
  deleteLabel,
  onDelete,
}: {
  actionsLabel: string;
  openLabel: string;
  onOpen: () => void;
  pdf?: PdfAction;
  deleteLabel: string;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" className="shrink-0" aria-label={actionsLabel}>
          <MoreVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-48">
        <DropdownMenuItem onSelect={onOpen}>
          <Pencil />
          {openLabel}
        </DropdownMenuItem>
        {pdf ? <PdfOpenDropdownMenuItem load={pdf.load} label={pdf.label} errorMessage={pdf.errorMessage} /> : null}
        {pdf ? (
          <PdfCopyLinkDropdownMenuItem load={pdf.load} label={pdf.copyLabel} errorMessage={pdf.errorMessage} />
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem variant="destructive" onSelect={onDelete}>
          <Trash2 />
          {deleteLabel}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
