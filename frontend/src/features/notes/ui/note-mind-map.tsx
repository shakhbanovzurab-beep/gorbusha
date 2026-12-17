import { useLocale, useTranslations } from "use-intl";

import { languageDirection } from "@/lib/language";

import { MIND_MAP_PADDING, wrapMindMapLabel } from "../domain/mind-map-export";
import { layoutMindMap, NODE_HEIGHT, NODE_WIDTH } from "../domain/mind-map-layout";
import type { MindMapNode } from "../domain/types";
import { MindMapDownloadMenu } from "./mind-map-download-menu";

const LINE_HEIGHT = 13;

function nodeClasses(depth: number) {
  if (depth === 0) return "fill-primary stroke-none";
  if (depth === 1) return "fill-card stroke-border";
  return "fill-background stroke-border";
}

function labelClasses(depth: number) {
  if (depth === 0) return "fill-primary-foreground";
  if (depth === 1) return "fill-card-foreground";
  return "fill-muted-foreground";
}

/**
 * The meeting's topics as a tree growing along the line of text: from the left in a left-to-right interface,
 * mirrored from the right in a right-to-left one. The topics are Leo's words, so each keeps its own direction.
 */
export function NoteMindMap({ root, title }: { readonly root: MindMapNode; readonly title: string }) {
  const t = useTranslations("notesNote");
  // The page may render on the server, where Radix's direction context isn't there: the language says it.
  const rtl = languageDirection(useLocale()) === "rtl";
  const { nodes, edges, width, height } = layoutMindMap(root, rtl);
  const viewWidth = width + MIND_MAP_PADDING * 2;
  const viewHeight = height + MIND_MAP_PADDING * 2;

  return (
    <figure className="flex flex-col gap-3">
      <div className="overflow-x-auto rounded-xl border bg-muted/30">
        <svg
          viewBox={`${-MIND_MAP_PADDING} ${-MIND_MAP_PADDING} ${viewWidth} ${viewHeight}`}
          width={viewWidth}
          height={viewHeight}
          className="mx-auto block max-w-none"
          role="img"
          aria-labelledby="mind-map-title"
        >
          <title id="mind-map-title">{t("mindMap.title", { topic: root.label })}</title>
          <g className="fill-none stroke-border" strokeWidth={1.5}>
            {edges.map(({ id, path }) => (
              <path key={id} d={path} />
            ))}
          </g>
          {nodes.map((node) => {
            const lines = wrapMindMapLabel(node.label);
            const centerX = node.x + NODE_WIDTH / 2;
            const firstY = node.y + NODE_HEIGHT / 2 - ((lines.length - 1) * LINE_HEIGHT) / 2 + 4;
            return (
              <g key={node.id}>
                <rect
                  x={node.x}
                  y={node.y}
                  width={NODE_WIDTH}
                  height={NODE_HEIGHT}
                  rx={8}
                  strokeWidth={1}
                  strokeDasharray={node.depth > 1 ? "4 3" : undefined}
                  className={nodeClasses(node.depth)}
                />
                <text
                  textAnchor="middle"
                  fontSize={11}
                  fontWeight={node.depth <= 1 ? 500 : 400}
                  className={labelClasses(node.depth)}
                >
                  {lines.map((line, index) => (
                    <tspan key={line} x={centerX} y={firstY + index * LINE_HEIGHT}>
                      {line}
                    </tspan>
                  ))}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <figcaption className="flex items-center justify-between gap-3">
        <span className="text-muted-foreground text-xs">{t("mindMap.caption")}</span>
        <MindMapDownloadMenu root={root} title={title} rtl={rtl} />
      </figcaption>
    </figure>
  );
}
