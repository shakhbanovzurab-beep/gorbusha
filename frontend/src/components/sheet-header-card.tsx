import type { ReactNode } from "react";

import { XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { SheetClose, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";

/**
 * A detail sheet's top card: icon, title with meta, status, action and its own close button. In one row on a wide
 * sheet; on a phone and in a narrow sheet the close button stays in the top corner, the badges share a line and
 * the action takes the last.
 */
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
    <SheetHeader className="@container mx-4 mt-4 gap-0 rounded-2xl border bg-muted/40 p-3 sm:mx-5 sm:mt-5 sm:p-4">
      <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 @xl:flex @xl:flex-wrap @xl:items-center">
        <div className="flex min-w-0 items-center gap-3 @xl:grow @xl:basis-60">
          <span
            aria-hidden="true"
            className="flex size-11 shrink-0 items-center justify-center rounded-xl border border-border bg-secondary text-muted-foreground [&>svg]:size-6 [&>svg]:stroke-[1.6] @xl:size-12"
          >
            {icon}
          </span>
          <Divider />
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <SheetTitle className="font-semibold text-lg leading-tight tracking-tight @xl:text-xl">{title}</SheetTitle>
            <SheetDescription className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 overflow-x-clip text-sm leading-snug">
              {meta}
            </SheetDescription>
            {detail ? <div className="hidden flex-wrap items-center gap-2 pt-0.5 @xl:flex">{detail}</div> : null}
          </div>
        </div>

        {status || detail ? (
          <div className="col-span-2 flex flex-wrap items-center gap-2 @xl:contents">
            {status ? (
              <>
                <Divider />
                <div className="flex shrink-0 items-center">{status}</div>
              </>
            ) : null}
            {detail ? <div className="flex flex-wrap items-center gap-2 @xl:hidden">{detail}</div> : null}
          </div>
        ) : null}

        <Divider />
        {action ? <div className="col-span-2 @xl:shrink-0">{action}</div> : null}
        <SheetClose asChild>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="col-start-2 row-start-1 size-9 rounded-full bg-muted/60 text-muted-foreground hover:bg-muted hover:text-foreground @xl:size-10"
          >
            <XIcon aria-hidden="true" className="size-4 @xl:size-5" />
            <span className="sr-only">Закрыть</span>
          </Button>
        </SheetClose>
      </div>
    </SheetHeader>
  );
}

/** One fact of the card's `meta`. A dot separates it from the previous one on the same line, never at a line's edge. */
export function SheetMetaItem({ children }: { children: ReactNode }) {
  // Точка стоит в промежутке слева: у первого факта строки она выходит за край и обрезается.
  return (
    <span className="relative inline-flex min-w-0 items-center gap-1.5 before:absolute before:top-1/2 before:-left-2.5 before:size-1 before:-translate-y-1/2 before:rounded-full before:bg-muted-foreground/50">
      {children}
    </span>
  );
}

/** Черта между частями шапки, когда они стоят в одну строку. */
function Divider() {
  return <span aria-hidden="true" className="hidden h-12 w-px shrink-0 bg-border @xl:block" />;
}
