"use client";

import { createContext, type ReactNode, useCallback, useContext, useRef, useState } from "react";

import { cn } from "cn";
import { useTranslations } from "use-intl";

type Tip = { x: number; y: number; title: string; lines: string[] };
type ShowTip = (event: { clientX: number; clientY: number }, title: string, lines?: string[]) => void;

const TipContext = createContext<ShowTip | null>(null);

/** Shows a tooltip at the pointer, inside the chart's own frame. */
export function useChartTooltip(): ShowTip {
  const show = useContext(TipContext);
  if (!show) throw new Error("useChartTooltip must be used inside <ChartSvg>");
  return show;
}

/** A hand-drawn SVG chart with the platform's hover tooltip and no animation. */
export function ChartSvg({
  viewBox,
  children,
  className,
  label,
}: {
  viewBox: string;
  children: ReactNode;
  className?: string;
  label?: string;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip | null>(null);
  const show = useCallback<ShowTip>((event, title, lines = []) => {
    const box = frame.current?.getBoundingClientRect();
    if (!box) return;
    const width = Math.min(192, Math.max(box.width - 16, 120));
    setTip({
      x: Math.min(Math.max(event.clientX - box.left + 12, 8), Math.max(box.width - width - 8, 8)),
      y: Math.max(event.clientY - box.top - 8, 8),
      title,
      lines,
    });
  }, []);
  return (
    <div
      ref={frame}
      className={cn("relative h-52 w-full", className)}
      onMouseLeave={() => setTip(null)}
      role="img"
      aria-label={label}
    >
      <TipContext.Provider value={show}>
        <svg viewBox={viewBox} className="h-full w-full overflow-visible" aria-hidden="true">
          {children}
        </svg>
      </TipContext.Provider>
      {tip ? (
        <div
          className="pointer-events-none absolute z-10 max-w-48 rounded-md border bg-popover px-2 py-1.5 text-popover-foreground text-xs shadow-md"
          style={{ left: tip.x, top: tip.y }}
          role="tooltip"
        >
          <div className="truncate font-medium">{tip.title}</div>
          {tip.lines.map((line) => (
            <div key={line} className="text-muted-foreground">
              {line}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/** The empty state of a chart whose columns cannot make the requested shape. */
export function ChartEmpty() {
  const t = useTranslations("leo");
  return (
    <div className="flex h-52 items-center justify-center rounded-lg border border-dashed px-4 text-center text-muted-foreground text-sm">
      {t("chart.noData")}
    </div>
  );
}
