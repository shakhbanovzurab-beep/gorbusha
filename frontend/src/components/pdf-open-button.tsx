"use client";

import type { ComponentProps } from "react";

import { FileText, Link2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { ContextMenuItem } from "@/components/ui/context-menu-items";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";
import { copyTextWhenReady } from "@/lib/copy-text";
import { openLinkInNewTab, type SharedDocumentLink } from "@/lib/open-pdf";

type LoadLink = () => Promise<SharedDocumentLink>;

function openPdf(load: LoadLink, errorMessage: string): void {
  void openLinkInNewTab(load).catch((error: unknown) => {
    toast.error(
      error instanceof Error && error.message === "popup_blocked" ? "Разрешите всплывающие окна" : errorMessage,
    );
  });
}

function copyPdfLink(load: LoadLink, errorMessage: string): void {
  void copyTextWhenReady(load().then((link) => link.url))
    .then(() => toast.success("Ссылка скопирована", { description: "Она открывает накладную 3 дня." }))
    .catch(() => toast.error(errorMessage));
}

type PdfActionProps = { load: LoadLink; label: string; errorMessage: string };

export function PdfOpenButton({
  load,
  label,
  errorMessage,
  className,
  variant = "outline",
  size = "sm",
}: PdfActionProps & {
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

/** Кнопка-значок рядом с «Накладная PDF»: кладёт в буфер ссылку, которой можно поделиться. */
export function PdfCopyLinkButton({ load, label, errorMessage, className }: PdfActionProps & { className?: string }) {
  return (
    <Button
      type="button"
      variant="outline"
      size="icon-sm"
      className={className}
      aria-label={label}
      title={label}
      onClick={() => copyPdfLink(load, errorMessage)}
    >
      <Link2 aria-hidden="true" />
    </Button>
  );
}

export function PdfOpenMenuItem({ load, label, errorMessage }: PdfActionProps) {
  return (
    <ContextMenuItem onSelect={() => openPdf(load, errorMessage)}>
      <FileText />
      {label}
    </ContextMenuItem>
  );
}

export function PdfCopyLinkMenuItem({ load, label, errorMessage }: PdfActionProps) {
  return (
    <ContextMenuItem onSelect={() => copyPdfLink(load, errorMessage)}>
      <Link2 />
      {label}
    </ContextMenuItem>
  );
}

export function PdfOpenDropdownMenuItem({ load, label, errorMessage }: PdfActionProps) {
  return (
    <DropdownMenuItem onSelect={() => openPdf(load, errorMessage)}>
      <FileText />
      {label}
    </DropdownMenuItem>
  );
}

export function PdfCopyLinkDropdownMenuItem({ load, label, errorMessage }: PdfActionProps) {
  return (
    <DropdownMenuItem onSelect={() => copyPdfLink(load, errorMessage)}>
      <Link2 />
      {label}
    </DropdownMenuItem>
  );
}
