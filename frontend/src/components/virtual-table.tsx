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
 * Each product is one `<tbody>` with its main row and optional details, so the measured
 * height includes an open offer list and no row pushes the virtual positions out of step.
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
  const tracks = columns.map((column) => column.width).join(" ");
  const virtualRows = virtualizer.getVirtualItems();
  const first = virtualRows[0];
  const last = virtualRows.at(-1);
  const topSpacer = first === undefined ? 0 : Math.max(0, first.start - scrollMargin);
  const bottomSpacer = last === undefined ? 0 : Math.max(0, virtualizer.getTotalSize() - last.end);

  useLayoutEffect(() => {
    setScrollMargin(headerRef.current?.offsetHeight || 40);
  }, []);

  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <div ref={scrollRef} className="max-h-[70vh] overflow-auto overscroll-contain">
        <table aria-label={ariaLabel} className="w-full min-w-[860px] table-fixed">
          <colgroup>
            {columns.map((column) => (
              <col key={column.key} style={{ width: column.width }} />
            ))}
          </colgroup>
          <thead ref={headerRef} className="sticky top-0 z-10 bg-card">
            <tr className="grid" style={{ gridTemplateColumns: tracks }}>
              {columns.map((column) => (
                <th
                  key={column.key}
                  className={cn(
                    "flex h-10 items-center px-3 font-medium text-foreground text-xs",
                    column.align === "end" && "justify-end text-end",
                    column.align === "center" && "justify-center text-center",
                  )}
                >
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody aria-hidden="true" className="block" style={{ height: topSpacer }}>
            <tr className="block">
              <td className="block" colSpan={columns.length} />
            </tr>
          </tbody>
          {virtualRows.map((virtualRow) => {
            const row = rows[virtualRow.index];
            const details = renderDetails?.(row);
            return (
              <tbody
                key={virtualRow.key}
                ref={virtualizer.measureElement}
                data-index={virtualRow.index}
                className="block"
              >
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
                    "grid border-b transition-colors hover:bg-muted/50",
                    rowClassName?.(row),
                    onRowClick && "cursor-pointer focus-visible:bg-muted/40 focus-visible:outline-none",
                  )}
                  style={{ gridTemplateColumns: tracks }}
                >
                  {renderCells(row, virtualRow.index)}
                </tr>
                {expanded?.(row) && details ? (
                  <tr className="block">
                    <td className="block" colSpan={columns.length}>
                      {details}
                    </td>
                  </tr>
                ) : null}
              </tbody>
            );
          })}
          <tbody aria-hidden="true" className="block" style={{ height: bottomSpacer }}>
            <tr className="block">
              <td className="block" colSpan={columns.length} />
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
    <td
      className={cn(
        "flex min-w-0 items-center px-3 py-3",
        align === "end" && "justify-end text-end",
        align === "center" && "justify-center text-center",
        className,
      )}
    >
      {children}
    </td>
  );
}
