"use client";

import { useState } from "react";

import { ChevronDown } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { frameDocument } from "../../domain/html-frame";

/** Цитата исходного письма под ответом: уйдёт с письмом как есть, её можно посмотреть или убрать. */
export function QuotePreview({ html }: { html: string }) {
  const t = useTranslations("mailCompose.compose");
  const [open, setOpen] = useState(false);
  return (
    <div className="border-t px-3 py-1.5">
      <Button variant="ghost" size="xs" onClick={() => setOpen(!open)} aria-expanded={open}>
        <ChevronDown data-icon="inline-start" className={open ? "rotate-180" : undefined} />
        {open ? t("hideQuote") : t("showQuote")}
      </Button>
      {open ? (
        <iframe
          title={t("showQuote")}
          srcDoc={frameDocument(html, { remoteImages: false, quoteLabel: "…", dark: false })}
          sandbox=""
          className="mt-1 h-40 w-full rounded-md border bg-background"
        />
      ) : null}
    </div>
  );
}
