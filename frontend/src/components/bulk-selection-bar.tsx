"use client";

import type { ReactNode } from "react";

import { cn } from "cn";
import { CheckSquare, X } from "lucide-react";

import { Button } from "@/components/ui/button";

const COUNT = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

/** The floating bar above a table while rows are selected; actions come in as children. */
export function BulkSelectionBar({
  count,
  pending = false,
  onClear,
  className,
  children,
}: {
  count: number;
  pending?: boolean;
  onClear: () => void;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      data-floating-bar
      className={cn(
        "fixed bottom-(--panel-dock) left-1/2 z-50 flex w-[min(42rem,calc(100vw-2rem))] -translate-x-1/2 flex-wrap items-center gap-2 rounded-xl border bg-popover px-3 py-2 shadow-lg",
        className,
      )}
    >
      <span className="flex items-center gap-2 font-medium text-sm">
        <CheckSquare className="size-4 text-muted-foreground" aria-hidden="true" />
        Выбрано: {COUNT.format(count)}
      </span>
      <div className="ms-auto flex min-w-0 flex-wrap items-center justify-end gap-2">
        {children}
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label="Снять выбор"
          onClick={onClear}
          disabled={pending}
        >
          <X />
        </Button>
      </div>
    </div>
  );
}
