"use client";

import { type ReactNode, useLayoutEffect, useRef, useState } from "react";

import { useVirtualizer } from "@tanstack/react-virtual";
import { cn } from "cn";

export interface VirtualTableColumn {
  key: string;
  header: ReactNode;
  /** A CSS width for the column: `40px`, `16%` or `auto`. */
  width: string;
  align?: "start" | "end" | "center";
}

interface VirtualTableProps<Row> {
  rows: readonly Row[];
  columns: readonly VirtualTableColumn[];
  rowKey: (row: Row) => string;
  renderCells: (row: Row, index: number) => ReactNode;
  renderDetails?: (row: Row) => ReactNode;
  expanded?: (row: Row) => boolean;
  onRowClick?: (row: Row) => void;
  rowClassName?: (row: Row) => string | undefined;
  estimateSize?: number;
  ariaLabel: string;
}

/**
 * A table that keeps a fixed header and mounts only the rows in and around the viewport.
 * The visible rows are normal table rows between two height spacers; each product is one
 * `<tbody>` with its main row and optional details, so an open offer list is measured with it.
 */
export function VirtualTable<Row>({
  rows,
  columns,
  rowKey,
  renderCells,
  renderDetails,
  expanded,
  onRowClick,
  rowClassName,
  estimateSize = 64,
  ariaLabel,
}: VirtualTableProps<Row>) {
  "use no memo";
  const scrollRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLTableSectionElement>(null);
  const [scrollMargin, setScrollMargin] = useState(0);
  // Библиотека намеренно держит изменяемый измеритель вне модели React Compiler;
  // это её устройство, а не ошибка: остальные компоненты компилятор оптимизирует.
  // react-doctor-disable-next-line react-hooks-js/incompatible-library
  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => estimateSize,
    overscan: 12,
    scrollMargin,
    getItemKey: (index) => rowKey(rows[index]),
  });
  const virtualRows = virtualizer.getVirtualItems();
  const first = virtualRows[0];
  const last = virtualRows.at(-1);
  const topSpacer = first === undefined ? 0 : Math.max(0, first.start - scrollMargin);
  const bottomSpacer = last === undefined ? 0 : Math.max(0, virtualizer.getTotalSize() - last.end);

  useLayoutEffect(() => {
    setScrollMargin(headerRef.current?.offsetHeight || 40);
  }, []);

  return (
    <div className="min-w-0">
      <div ref={scrollRef} className="max-h-[70vh] overflow-auto overscroll-contain">
        <table aria-label={ariaLabel} className="w-full min-w-[860px] table-fixed">
          <colgroup>
            {columns.map((column) => (
              <col key={column.key} style={{ width: column.width }} />
            ))}
          </colgroup>
          <thead ref={headerRef} className="sticky top-0 z-10 bg-muted/60 backdrop-blur">
            <tr className="border-b">
              {columns.map((column) => (
                <th
                  key={column.key}
                  className={cn(
                    "px-2 py-2 text-start align-middle font-medium text-muted-foreground text-xs uppercase tracking-wide",
                    column.align === "end" && "text-end",
                    column.align === "center" && "text-center",
                  )}
                >
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody aria-hidden="true">
            <tr style={{ height: topSpacer }}>
              <td colSpan={columns.length} />
            </tr>
          </tbody>
          {virtualRows.map((virtualRow) => {
            const row = rows[virtualRow.index];
            const details = renderDetails?.(row);
            return (
              <tbody key={virtualRow.key} ref={virtualizer.measureElement} data-index={virtualRow.index}>
                <tr
                  tabIndex={onRowClick ? 0 : -1}
                  onClick={
                    onRowClick
                      ? (event) => {
                          const target = event.target;
                          if (
                            target instanceof HTMLElement &&
                            target.closest("button,input,label,a,[role='checkbox'],[role='button']")
                          ) {
                            return;
                          }
                          onRowClick(row);
                        }
                      : undefined
                  }
                  onKeyDown={
                    onRowClick
                      ? (event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            onRowClick(row);
                          }
                        }
                      : undefined
                  }
                  className={cn(
                    "border-b transition-colors hover:bg-muted/40",
                    virtualRow.index % 2 === 1 && "bg-muted/20",
                    rowClassName?.(row),
                    onRowClick && "cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none",
                  )}
                >
                  {renderCells(row, virtualRow.index)}
                </tr>
                {expanded?.(row) && details ? (
                  <tr>
                    <td colSpan={columns.length}>{details}</td>
                  </tr>
                ) : null}
              </tbody>
            );
          })}
          <tbody aria-hidden="true">
            <tr style={{ height: bottomSpacer }}>
              <td colSpan={columns.length} />
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** One native cell with the alignment its column declares. */
export function VirtualCell({
  children,
  align,
  className,
}: {
  children: ReactNode;
  align?: "start" | "end" | "center";
  className?: string;
}) {
  return (
    <td className={cn("px-2 py-1.5 align-middle", className)}>
      <div
        className={cn(
          "flex min-w-0 items-center",
          align === "end" && "justify-end text-end",
          align === "center" && "justify-center text-center",
        )}
      >
        {children}
      </div>
    </td>
  );
}
