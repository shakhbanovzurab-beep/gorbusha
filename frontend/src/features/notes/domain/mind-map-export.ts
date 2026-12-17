import { layoutMindMap, NODE_HEIGHT, NODE_WIDTH } from "./mind-map-layout";
import type { MindMapNode } from "./types";

export const MIND_MAP_PADDING = 16;
export const MIND_MAP_FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const MAX_UNITS = 23;
const MAX_LINES = 2;
const LINE_HEIGHT = 13;
const WIDE = /[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe4f\uff00-\uff60\uffe0-\uffe6]/u;
const COMBINING = /\p{M}/u;
const RTL_TEXT = /[\u0590-\u08ff\u200f\ufb1d-\ufdff\ufe70-\ufefc]/u;

export interface MindMapPalette {
  background: string;
  card: string;
  cardForeground: string;
  primary: string;
  primaryForeground: string;
  mutedForeground: string;
  border: string;
}

/** Neutral theme colours, used when the page is not there to give its own (for example in a test). */
export const FALLBACK_MIND_MAP_PALETTE: MindMapPalette = {
  background: "#ffffff",
  card: "#ffffff",
  cardForeground: "#252525",
  primary: "#343434",
  primaryForeground: "#fafafa",
  mutedForeground: "#737373",
  border: "#e5e5e5",
};

export type MindMapFormat = "png" | "svg";

interface SvgOptions {
  readonly rtl: boolean;
  readonly palette: MindMapPalette;
  readonly title: string;
}

const escapeXml = (text: string) =>
  text.replace(/[&<>"']/g, (character) => {
    switch (character) {
      case "&":
        return "&amp;";
      case "<":
        return "&lt;";
      case ">":
        return "&gt;";
      case '"':
        return "&quot;";
      default:
        return "&apos;";
    }
  });

const textUnits = (text: string) => {
  let units = 0;
  for (const character of text) {
    if (COMBINING.test(character)) continue;
    if (WIDE.test(character)) units += 1.75;
    else if (/\s/.test(character)) units += 0.5;
    else units += 1;
  }
  return units;
};

function fitLine(text: string): string {
  if (textUnits(text) <= MAX_UNITS) return text;
  let fitted = "";
  for (const character of text) {
    if (textUnits(`${fitted}${character}…`) > MAX_UNITS) break;
    fitted += character;
  }
  return `${fitted.trimEnd()}…`;
}

/** The label in at most two centred lines of the node's width, the rest cut with an ellipsis. */
export function wrapMindMapLabel(label: string): string[] {
  const words = label.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [""];
  const lines: string[] = [];
  let current = "";
  const push = () => {
    if (current) lines.push(current);
    current = "";
  };
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (textUnits(candidate) <= MAX_UNITS) {
      current = candidate;
      continue;
    }
    push();
    if (textUnits(word) <= MAX_UNITS) {
      current = word;
      continue;
    }
    for (const character of word) {
      if (current && textUnits(`${current}${character}`) > MAX_UNITS) push();
      current += character;
    }
  }
  push();
  if (lines.length <= MAX_LINES) return lines;
  return [lines[0], fitLine(lines.slice(1).join(" "))];
}

const coordinate = (value: number) => (Number.isInteger(value) ? String(value) : value.toFixed(1));

function nodeStyle(depth: number, palette: MindMapPalette) {
  if (depth === 0) {
    return { fill: palette.primary, stroke: "none", ink: palette.primaryForeground, dash: "", weight: 500 };
  }
  if (depth === 1) {
    return { fill: palette.card, stroke: palette.border, ink: palette.cardForeground, dash: "", weight: 500 };
  }
  return {
    fill: palette.background,
    stroke: palette.border,
    ink: palette.mutedForeground,
    dash: ' stroke-dasharray="4 3"',
    weight: 400,
  };
}

const cleanFileName = (title: string) => {
  let cleaned = "";
  for (const character of title) {
    const code = character.charCodeAt(0);
    cleaned += code < 32 || code === 127 ? " " : character;
  }
  return cleaned
    .replace(/[\\/:*?"<>|]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/[. ]+$/g, "")
    .slice(0, 80)
    .trim();
};

/** A self-contained SVG of the mind map: no page styles, fonts or classes are needed to open it. */
export function mindMapSvg(root: MindMapNode, options: SvgOptions): { svg: string; width: number; height: number } {
  const { nodes, edges, width, height } = layoutMindMap(root, options.rtl);
  const viewWidth = width + MIND_MAP_PADDING * 2;
  const viewHeight = height + MIND_MAP_PADDING * 2;
  const { palette } = options;
  const edgePaths = edges.map(({ path }) => `<path d="${path}"/>`).join("");
  const nodeGroups = nodes
    .map((node) => {
      const tone = nodeStyle(node.depth, palette);
      const direction = RTL_TEXT.test(node.label) ? "rtl" : "ltr";
      const lines = wrapMindMapLabel(node.label);
      const centerX = node.x + NODE_WIDTH / 2;
      const firstY = node.y + NODE_HEIGHT / 2 - ((lines.length - 1) * LINE_HEIGHT) / 2 + 4;
      const spans = lines
        .map(
          (line, index) =>
            `<tspan x="${coordinate(centerX)}" y="${coordinate(firstY + index * LINE_HEIGHT)}">${escapeXml(line)}</tspan>`,
        )
        .join("");
      return `<g><rect x="${coordinate(node.x)}" y="${coordinate(node.y)}" width="${NODE_WIDTH}" height="${NODE_HEIGHT}" rx="8" fill="${escapeXml(tone.fill)}" stroke="${escapeXml(tone.stroke)}" stroke-width="1"${tone.dash}/><text text-anchor="middle" direction="${direction}" font-family="${escapeXml(MIND_MAP_FONT)}" font-size="11" font-weight="${tone.weight}" fill="${escapeXml(tone.ink)}">${spans}</text></g>`;
    })
    .join("");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${viewWidth}" height="${viewHeight}" viewBox="${-MIND_MAP_PADDING} ${-MIND_MAP_PADDING} ${viewWidth} ${viewHeight}" role="img"><title>${escapeXml(options.title)}</title><rect x="${-MIND_MAP_PADDING}" y="${-MIND_MAP_PADDING}" width="${viewWidth}" height="${viewHeight}" fill="${escapeXml(palette.background)}"/><g fill="none" stroke="${escapeXml(palette.border)}" stroke-width="1.5">${edgePaths}</g>${nodeGroups}</svg>`;
  return { svg, width: viewWidth, height: viewHeight };
}

/** A file name for a downloaded map, keeping the title's words and changing only unsafe characters. */
export function mindMapFileName(title: string, format: MindMapFormat): string {
  return `${cleanFileName(title) || "mind-map"}.${format}`;
}
