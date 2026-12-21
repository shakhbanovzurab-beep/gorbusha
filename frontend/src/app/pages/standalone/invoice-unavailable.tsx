"use client";

import { FileX } from "lucide-react";
import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";

/** Куда ведёт истёкшая или неизвестная ссылка на накладную; страница открывается без входа. */
export function Component() {
  const t = useTranslations("invoices");
  return (
    <>
      <PageMeta title={t("unavailable.metaTitle")} />
      <main className="flex min-h-dvh flex-col items-center justify-center bg-background px-4 py-12">
        <div className="w-full max-w-md rounded-2xl border bg-card p-6 text-center shadow-sm">
          <FileX className="mx-auto size-10 text-muted-foreground" aria-hidden="true" />
          <h1 className="mt-4 text-balance font-semibold text-lg">{t("unavailable.title")}</h1>
          <p className="mt-2 text-pretty text-muted-foreground text-sm">{t("unavailable.description")}</p>
        </div>
      </main>
    </>
  );
}
