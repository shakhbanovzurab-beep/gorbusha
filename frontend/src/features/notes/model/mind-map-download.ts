import {
  FALLBACK_MIND_MAP_PALETTE,
  type MindMapFormat,
  type MindMapPalette,
  mindMapFileName,
  mindMapSvg,
} from "../domain/mind-map-export";
import type { MindMapNode } from "../domain/types";

function toRgb(color: string): string {
  const canvas = document.createElement("canvas");
  canvas.width = 1;
  canvas.height = 1;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return color;
  context.fillStyle = color;
  context.fillRect(0, 0, 1, 1);
  const [red, green, blue, alpha] = context.getImageData(0, 0, 1, 1).data;
  return alpha === 255
    ? `rgb(${red}, ${green}, ${blue})`
    : `rgba(${red}, ${green}, ${blue}, ${(alpha / 255).toFixed(3)})`;
}

function themeColor(token: string, fallback: string): string {
  if (typeof document === "undefined") return fallback;
  const probe = document.createElement("span");
  probe.style.color = `var(--${token})`;
  probe.style.display = "none";
  document.body.append(probe);
  const color = getComputedStyle(probe).color;
  probe.remove();
  return color && color !== "rgba(0, 0, 0, 0)" ? toRgb(color) : fallback;
}

/** The palette of the screen's theme, so the exported picture matches what the person sees. */
export function readMindMapPalette(): MindMapPalette {
  return {
    background: themeColor("background", FALLBACK_MIND_MAP_PALETTE.background),
    card: themeColor("card", FALLBACK_MIND_MAP_PALETTE.card),
    cardForeground: themeColor("card-foreground", FALLBACK_MIND_MAP_PALETTE.cardForeground),
    primary: themeColor("primary", FALLBACK_MIND_MAP_PALETTE.primary),
    primaryForeground: themeColor("primary-foreground", FALLBACK_MIND_MAP_PALETTE.primaryForeground),
    mutedForeground: themeColor("muted-foreground", FALLBACK_MIND_MAP_PALETTE.mutedForeground),
    border: themeColor("border", FALLBACK_MIND_MAP_PALETTE.border),
  };
}

function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("Mind map image failed to load"));
    image.src = url;
  });
}

interface DownloadOptions {
  readonly rtl: boolean;
  readonly title: string;
}

/** Saves the mind map as a standalone SVG or as a 2x PNG for slides and chats. */
export async function downloadMindMap(root: MindMapNode, format: MindMapFormat, options: DownloadOptions) {
  const title = options.title || root.label;
  const { svg, width, height } = mindMapSvg(root, {
    rtl: options.rtl,
    palette: readMindMapPalette(),
    title,
  });
  const name = mindMapFileName(title, format);
  if (format === "svg") {
    saveBlob(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }), name);
    return;
  }
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }));
  try {
    const image = await loadImage(url);
    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Canvas is unavailable");
    context.scale(scale, scale);
    context.drawImage(image, 0, 0, width, height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("PNG could not be created");
    saveBlob(blob, name);
  } finally {
    URL.revokeObjectURL(url);
  }
}
