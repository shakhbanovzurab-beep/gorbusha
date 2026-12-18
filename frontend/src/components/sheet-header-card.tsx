import type { ReactNode } from "react";

import { XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { SheetClose, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";

/** A detail sheet's top card: icon, title with meta, status, action and its own close button. */
export function SheetHeaderCard({
  icon,
  title,
  meta,
  detail,
  status,
  action,
}: {
  icon: ReactNode;
  title: ReactNode;
  meta: ReactNode;
  detail?: ReactNode;
  status?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <SheetHeader className="mx-4 mt-4 gap-0 rounded-2xl border bg-muted/40 p-3 sm:mx-5 sm:mt-5 sm:p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-3">
        <div className="flex min-w-0 grow basis-60 items-center gap-3">
          <span
            aria-hidden="true"
            className="flex size-11 shrink-0 items-center justify-center rounded-xl border border-border bg-secondary text-muted-foreground [&>svg]:size-6 [&>svg]:stroke-[1.6] sm:size-12"
          >
            {icon}
          </span>
          <span aria-hidden="true" className="hidden h-12 w-px shrink-0 bg-border sm:block" />
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <SheetTitle className="truncate font-semibold text-lg tracking-tight sm:text-xl">{title}</SheetTitle>
            <SheetDescription className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-sm leading-snug">
              {meta}
            </SheetDescription>
            {detail ? <div className="flex flex-wrap items-center gap-2 pt-0.5">{detail}</div> : null}
          </div>
        </div>

        {status ? (
          <>
            <span aria-hidden="true" className="hidden h-12 w-px shrink-0 bg-border md:block" />
            <div className="flex shrink-0 items-center">{status}</div>
          </>
        ) : null}

        <span aria-hidden="true" className="hidden h-12 w-px shrink-0 bg-border sm:block" />
        <div className="flex shrink-0 items-center gap-2">
          {action}
          <SheetClose asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="size-9 rounded-full bg-muted/60 text-muted-foreground hover:bg-muted hover:text-foreground sm:size-10"
            >
              <XIcon aria-hidden="true" className="size-4 sm:size-5" />
              <span className="sr-only">Закрыть</span>
            </Button>
          </SheetClose>
        </div>
      </div>
    </SheetHeader>
  );
}
