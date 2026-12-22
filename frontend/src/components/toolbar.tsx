import type { ReactNode } from "react";

import { cn } from "cn";
import { Search } from "lucide-react";

import { Input } from "@/components/ui/input";

/**
 * Панель над списком. На широком экране всё стоит в одну строку с переносом. На телефоне первая строка — поиск и
 * главное действие, вторая — `ToolbarStrip` с остальными.
 */
export function Toolbar({ children }: { children: ReactNode }) {
  return <div className="flex min-w-0 flex-wrap items-center gap-2">{children}</div>;
}

/** Поиск панели: занимает всё место, которое оставили остальные элементы. */
export function ToolbarSearch({
  value,
  onChange,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  /** И подсказка в пустом поле, и имя поля для скринридера. */
  label: string;
}) {
  return (
    <div className="relative min-w-0 flex-1 md:min-w-56">
      <Search
        className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
        aria-hidden="true"
      />
      <Input
        type="search"
        enterKeyHint="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={label}
        aria-label={label}
        className="text-ellipsis ps-8"
      />
    </div>
  );
}

/**
 * Фильтры и второстепенные действия. На телефоне — одна строка от края до края экрана, которая листается пальцем;
 * с планшета обёртка исчезает (`contents`), и элементы встают в общую строку панели.
 */
export function ToolbarStrip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        "no-scrollbar scroll-fade-x order-last -mx-4 -my-1 flex min-w-0 basis-[calc(100%+2rem)] items-center gap-2 overflow-x-auto overscroll-x-contain px-4 py-1 *:shrink-0 *:data-[slot=segmented-track]:w-auto *:data-[slot=segmented-track]:max-w-none md:contents",
        className,
      )}
    >
      {children}
    </div>
  );
}
