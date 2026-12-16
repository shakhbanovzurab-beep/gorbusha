"use client";

import { type ReactNode, useLayoutEffect, useRef, useState } from "react";

import { measureElement as measureRow, useWindowVirtualizer } from "@tanstack/react-virtual";
import { cn } from "cn";

import { measuredRowHeight } from "@/lib/virtual-table-height";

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
  minWidth?: string;
  ariaLabel: string;
}

/**
 * A table that keeps the page's own scroll and mounts only the rows in and around the
 * viewport. Visible rows are normal table rows between two height spacers; each product is
 * one `<tbody>` with its main row and optional details, so an open offer list is measured
 * with its content. Nothing scrolls inside a fixed-height window.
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
  minWidth = "860px",
  ariaLabel,
}: VirtualTableProps<Row>) {
  "use no memo";
  const headerRef = useRef<HTMLTableSectionElement>(null);
  const [scrollMargin, setScrollMargin] = useState(0);
  // Библиотека намеренно держит изменяемый измеритель вне модели React Compiler;
  // это её устройство, а не ошибка: остальные компоненты компилятор оптимизирует.
  // react-doctor-disable-next-line react-hooks-js/incompatible-library
  const virtualizer = useWindowVirtualizer({
    count: rows.length,
    estimateSize: () => estimateSize,
    overscan: 12,
    scrollMargin,
    getItemKey: (index) => rowKey(rows[index]),
    // Скрытая строка измеряется нулём и иначе заставляет виртуализатор раскрывать весь список.
    measureElement: (element, entry, instance) => measuredRowHeight(measureRow(element, entry, instance), estimateSize),
  });
  const virtualRows = virtualizer.getVirtualItems();
  const first = virtualRows[0];
  const last = virtualRows.at(-1);
  const topSpacer = first === undefined ? 0 : Math.max(0, first.start - scrollMargin);
  const bottomSpacer = last === undefined ? 0 : Math.max(0, virtualizer.getTotalSize() - last.end);

  useLayoutEffect(() => {
    const tableHeader = headerRef.current;
    if (tableHeader === null) return;
    setScrollMargin(Math.max(0, tableHeader.getBoundingClientRect().bottom + window.scrollY));
  }, []);

  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <div className="overflow-x-auto">
        <table aria-label={ariaLabel} className="w-full table-fixed" style={{ minWidth }}>
          <colgroup>
            {columns.map((column) => (
              <col key={column.key} style={{ width: column.width }} />
            ))}
          </colgroup>
          <thead ref={headerRef} className="sticky top-0 z-10 bg-card">
            <tr className="bg-muted/40">
              {columns.map((column) => (
                <th
                  key={column.key}
                  className={cn(
                    "h-10 px-3 text-start align-middle font-medium text-foreground text-xs",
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
                    "border-b transition-colors hover:bg-muted/50",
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
    <td className={cn("px-3 py-3 align-middle", className)}>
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
