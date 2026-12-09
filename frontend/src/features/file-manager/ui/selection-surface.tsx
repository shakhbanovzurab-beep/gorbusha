"use client";

import { type ReactNode, type PointerEvent as ReactPointerEvent, useRef, useState } from "react";

import { cn } from "cn";

import { useFileManager } from "./file-manager-store";

type Box = { x: number; y: number; width: number; height: number };

const intersects = (box: Box, item: DOMRect) =>
  box.x < item.right && box.x + box.width > item.left && box.y < item.bottom && box.y + box.height > item.top;

/** Drag on empty space to select the file and folder cards it touches. */
export function SelectionSurface({ children }: { children: ReactNode }) {
  const { selected, setSelected } = useFileManager();
  const root = useRef<HTMLDivElement>(null);
  const start = useRef<{ x: number; y: number; targetId: string | null } | null>(null);
  const moved = useRef(false);
  const [box, setBox] = useState<Box | null>(null);

  const targetIdOf = (target: Element): string | null =>
    target.closest<HTMLElement>("[data-selectable-id]")?.dataset.selectableId ?? null;

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    const target = event.target as Element;
    if (target.closest("button, a, input, [role='menu']")) return;
    const targetId = targetIdOf(target);
    // A selected file is dragged to a folder by dnd-kit; any other card starts the marquee.
    if (targetId?.startsWith("file:") && selected.has(targetId)) return;
    const element = root.current;
    if (!element) return;
    event.preventDefault();
    element.setPointerCapture(event.pointerId);
    moved.current = false;
    start.current = { x: event.clientX, y: event.clientY, targetId };
  };

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!start.current || !root.current) return;
    const current = { x: event.clientX, y: event.clientY };
    const next = {
      x: Math.min(start.current.x, current.x),
      y: Math.min(start.current.y, current.y),
      width: Math.abs(current.x - start.current.x),
      height: Math.abs(current.y - start.current.y),
    };
    if (!moved.current && next.width < 4 && next.height < 4) return;
    if (!moved.current) {
      moved.current = true;
      setSelected(new Set());
    }
    setBox(next);
    const ids = new Set<string>();
    for (const element of root.current.querySelectorAll<HTMLElement>("[data-selectable-id]")) {
      const id = element.dataset.selectableId;
      if (id && intersects(next, element.getBoundingClientRect())) ids.add(id);
    }
    setSelected(ids);
  };

  const finish = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (!start.current) return;
    if (!moved.current) {
      if (start.current.targetId) {
        const id = start.current.targetId;
        const next = new Set(selected);
        if (next.has(id)) next.delete(id);
        else next.add(id);
        setSelected(next);
      } else {
        setSelected(new Set());
      }
    }
    start.current = null;
    moved.current = false;
    setBox(null);
    if (root.current?.hasPointerCapture(event.pointerId)) root.current.releasePointerCapture(event.pointerId);
  };

  return (
    <div
      ref={root}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={finish}
      onPointerCancel={finish}
      className={cn("relative pb-8", box && "select-none")}
    >
      {children}
      {box ? (
        <div
          className="pointer-events-none fixed z-50 border border-primary bg-primary/10"
          style={{ left: box.x, top: box.y, width: box.width, height: box.height }}
          aria-hidden="true"
        />
      ) : null}
    </div>
  );
}
