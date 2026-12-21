"use client";

import { type ComponentProps, useEffect, useState } from "react";

import { Check, FileText, Link2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { ContextMenuItem } from "@/components/ui/context-menu-items";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";
import { copyTextWhenReady } from "@/lib/copy-text";
import { type DocumentLinkRequest, linkToShare, openLinkInNewTab, type SharedDocumentLink } from "@/lib/open-pdf";

type LoadLink = (request: DocumentLinkRequest) => Promise<SharedDocumentLink>;

function openPdf(load: LoadLink, errorMessage: string): void {
  void openLinkInNewTab(() => load({ short: false })).catch((error: unknown) => {
    toast.error(
      error instanceof Error && error.message === "popup_blocked" ? "Разрешите всплывающие окна" : errorMessage,
    );
  });
}

const COPIED_MS = 2000;

function copyPdfLink(load: LoadLink, errorMessage: string): Promise<boolean> {
  return copyTextWhenReady(linkToShare(load))
    .then(() => {
      toast.success("Ссылка скопирована", { description: "Она открывает накладную 3 дня." });
      return true;
    })
    .catch(() => {
      toast.error(errorMessage);
      return false;
    });
}

/** Галочка на 2 секунды после удачного копирования: видно, что нажатие сработало. */
function useCopyLink(load: LoadLink, errorMessage: string) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), COPIED_MS);
    return () => window.clearTimeout(timer);
  }, [copied]);
  const copy = () => {
    void copyPdfLink(load, errorMessage).then(setCopied);
  };
  return { copied, copy };
}

const COPIED_LABEL = "Ссылка скопирована";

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
  const { copied, copy } = useCopyLink(load, errorMessage);
  return (
    <Button
      type="button"
      variant="outline"
      size="icon-sm"
      className={className}
      aria-label={copied ? COPIED_LABEL : label}
      title={copied ? COPIED_LABEL : label}
      onClick={copy}
    >
      {copied ? (
        <Check aria-hidden="true" className="text-emerald-600 dark:text-emerald-400" />
      ) : (
        <Link2 aria-hidden="true" />
      )}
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
  const { copied, copy } = useCopyLink(load, errorMessage);
  return (
    <ContextMenuItem
      onSelect={(event) => {
        // Меню остаётся открытым, чтобы показать галочку.
        event.preventDefault();
        copy();
      }}
    >
      {copied ? <Check className="text-emerald-600 dark:text-emerald-400" /> : <Link2 />}
      {copied ? COPIED_LABEL : label}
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
  const { copied, copy } = useCopyLink(load, errorMessage);
  return (
    <DropdownMenuItem
      onSelect={(event) => {
        // Меню остаётся открытым, чтобы показать галочку.
        event.preventDefault();
        copy();
      }}
    >
      {copied ? <Check className="text-emerald-600 dark:text-emerald-400" /> : <Link2 />}
      {copied ? COPIED_LABEL : label}
    </DropdownMenuItem>
  );
}
