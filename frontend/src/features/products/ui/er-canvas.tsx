"use client";

import { useId, useLayoutEffect, useRef, useState } from "react";

import { CATALOG_RELATIONS, CATALOG_SCHEMA } from "../domain/schema";
import { ErTableCard, ErViewCard } from "./er-card";
import { type Box, layoutRelations } from "./er-paths";

const CORE = ["vendors", "price_list_imports", "catalog_product_aliases", "markup_rules"];
const MIDDLE = ["price_lists", "catalog_products", "markup_overrides"];
const RIGHT = ["product_offers", "market_listings"];

function card(name: string) {
  const table = CATALOG_SCHEMA.find((item) => item.name === name);
  return table ? <ErTableCard key={name} table={table} /> : null;
}

/** The measured cards and the straight links between them. */
export function ErCanvas() {
  const canvas = useRef<HTMLDivElement>(null);
  const [boxes, setBoxes] = useState<ReadonlyMap<string, Box>>(new Map());
  const marker = useId().replaceAll(":", "");
  const paths = layoutRelations(boxes, CATALOG_RELATIONS);

  useLayoutEffect(() => {
    const host = canvas.current;
    if (!host) return;
    const measure = () => {
      const base = host.getBoundingClientRect();
      const found = new Map<string, Box>();
      host.querySelectorAll<HTMLElement>("[data-er-table]").forEach((node) => {
        const name = node.dataset.erTable;
        if (!name) return;
        const rect = node.getBoundingClientRect();
        found.set(name, {
          x: rect.left - base.left,
          y: rect.top - base.top,
          width: rect.width,
          height: rect.height,
        });
      });
      setBoxes(found);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(host);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, []);

  return (
    <div ref={canvas} className="relative min-w-[1120px] px-10 py-8">
      <svg aria-hidden="true" className="pointer-events-none absolute inset-0 z-0 size-full overflow-visible">
        <defs>
          <marker id={`er-arrow-${marker}`} markerHeight="7" markerWidth="7" orient="auto" refX="6" refY="3.5">
            <path d="M0,0 L7,3.5 L0,7 Z" fill="currentColor" />
          </marker>
        </defs>
        {paths.map((path) => (
          <g key={path.key} className="text-muted-foreground">
            <path
              d={path.d}
              fill="none"
              stroke="currentColor"
              strokeDasharray={path.dashed ? "5 5" : undefined}
              strokeWidth="1.5"
              markerEnd={`url(#er-arrow-${marker})`}
            />
            <text
              x={path.labelX}
              y={path.labelY}
              textAnchor={path.anchor}
              fill="var(--card)"
              fontSize="10"
              fontWeight="500"
              paintOrder="stroke"
              stroke="var(--card)"
              strokeWidth="4"
            >
              {path.label}
            </text>
            <text
              x={path.labelX}
              y={path.labelY}
              textAnchor={path.anchor}
              fill="currentColor"
              fontSize="10"
              fontWeight="500"
            >
              {path.label}
            </text>
          </g>
        ))}
      </svg>

      <div className="relative z-10 grid grid-cols-3 items-start gap-x-20 gap-y-8">
        <div className="flex flex-col gap-8">{CORE.map(card)}</div>
        <div className="flex flex-col gap-8">{MIDDLE.map(card)}</div>
        <div className="flex flex-col gap-8">
          {RIGHT.map(card)}
          <ErViewCard />
        </div>
      </div>
    </div>
  );
}
