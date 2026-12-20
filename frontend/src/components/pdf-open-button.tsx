"use client";

import type { ComponentProps } from "react";

import { FileText } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { ContextMenuItem } from "@/components/ui/context-menu-items";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";
import { openPdfInNewTab } from "@/lib/open-pdf";

function openPdf(load: () => Promise<Blob>, errorMessage: string): void {
  void openPdfInNewTab(load).catch((error: unknown) => {
    toast.error(
      error instanceof Error && error.message === "popup_blocked" ? "Разрешите всплывающие окна" : errorMessage,
    );
  });
}

export function PdfOpenButton({
  load,
  label,
  errorMessage,
  className,
  variant = "outline",
  size = "sm",
}: {
  load: () => Promise<Blob>;
  label: string;
  errorMessage: string;
  className?: string;
  variant?: ComponentProps<typeof Button>["variant"];
  size?: ComponentProps<typeof Button>["size"];
}) {
  return (
    <Button
      type="button"
      variant={variant}
      size={size}
      className={className}
      onClick={() => openPdf(load, errorMessage)}
    >
      <FileText aria-hidden="true" />
      {label}
    </Button>
  );
}

export function PdfOpenMenuItem({
  load,
  label,
  errorMessage,
}: {
  load: () => Promise<Blob>;
  label: string;
  errorMessage: string;
}) {
  return (
    <ContextMenuItem onSelect={() => openPdf(load, errorMessage)}>
      <FileText />
      {label}
    </ContextMenuItem>
  );
}

export function PdfOpenDropdownMenuItem({
  load,
  label,
  errorMessage,
}: {
  load: () => Promise<Blob>;
  label: string;
  errorMessage: string;
}) {
  return (
    <DropdownMenuItem onSelect={() => openPdf(load, errorMessage)}>
      <FileText />
      {label}
    </DropdownMenuItem>
  );
}
