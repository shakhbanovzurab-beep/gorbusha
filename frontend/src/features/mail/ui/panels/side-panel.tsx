"use client";

import type { ReactNode } from "react";

import { X } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useSidebar } from "@/components/ui/sidebar";

import { mailRoute } from "../../model/mail-route";

/** Правая панель почты, как в Timeweb: колонка рядом со списком на компьютере, шторка на телефоне. */
export function SidePanel({ title, children }: { title: string; children: ReactNode }) {
  const t = useTranslations("mailPanels");
  const { isMobile } = useSidebar();
  const header = (
    <div className="flex items-center justify-between gap-2 px-4 pt-4 pb-2">
      <h2 className="truncate font-semibold text-lg">{title}</h2>
      <Button variant="ghost" size="icon-sm" onClick={mailRoute.closePanel} aria-label={t("close")} title={t("close")}>
        <X />
      </Button>
    </div>
  );
  if (isMobile)
    return (
      <Sheet open onOpenChange={(open) => (open ? undefined : mailRoute.closePanel())}>
        <SheetContent side="right" showCloseButton={false} className="w-[22rem] max-w-full gap-0 p-0">
          <SheetTitle className="sr-only">{title}</SheetTitle>
          <SheetDescription className="sr-only">{title}</SheetDescription>
          {header}
          <div className="flex min-h-0 flex-1 flex-col">{children}</div>
        </SheetContent>
      </Sheet>
    );
  return (
    <aside aria-label={title} className="flex w-80 shrink-0 flex-col border-s bg-background xl:w-96">
      {header}
      <div className="flex min-h-0 flex-1 flex-col">{children}</div>
    </aside>
  );
}
