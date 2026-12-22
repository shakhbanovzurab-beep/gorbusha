import type { ReactNode } from "react";

/**
 * Вкладки, которым может не хватить ширины: ряд листается вбок и не переносится. Нижний отступ оставляет место
 * подчёркиванию активной вкладки, которое components/ui/tabs рисует под рядом.
 */
export function TabsScroller({ children }: { children: ReactNode }) {
  return (
    <div className="no-scrollbar -mb-1.5 flex min-w-0 max-w-full overflow-x-auto overscroll-x-contain pb-1.5 *:shrink-0">
      {children}
    </div>
  );
}
