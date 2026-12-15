import type { MailPlace } from "./types";

export function samePlace(a: MailPlace, b: MailPlace): boolean {
  if (a.kind !== b.kind) return false;
  if (a.kind === "view" && b.kind === "view") return a.view === b.view;
  if (a.kind === "folder" && b.kind === "folder") return a.folderId === b.folderId;
  if (a.kind === "label" && b.kind === "label") return a.labelId === b.labelId;
  return true;
}

/** Виды, где письма группируются в цепочки, как в Timeweb: «N цепочек». */
export function threaded(place: MailPlace): boolean {
  return place.kind === "folder" || (place.kind === "view" && ["inbox", "archive", "important"].includes(place.view));
}

export const LABEL_COLORS = ["gray", "red", "orange", "yellow", "green", "teal", "blue", "violet", "pink"] as const;

/** Цвет метки — именованный цвет палитры Tailwind (AGENTS.md: без произвольных значений). */
export const LABEL_DOT: Record<(typeof LABEL_COLORS)[number], string> = {
  gray: "bg-zinc-400",
  red: "bg-red-500",
  orange: "bg-orange-500",
  yellow: "bg-amber-400",
  green: "bg-emerald-500",
  teal: "bg-teal-500",
  blue: "bg-blue-500",
  violet: "bg-violet-500",
  pink: "bg-pink-500",
};

/** Цвет иконки папки — та же палитра, что у меток. */
export const LABEL_TEXT: Record<(typeof LABEL_COLORS)[number], string> = {
  gray: "text-zinc-500",
  red: "text-red-500",
  orange: "text-orange-500",
  yellow: "text-amber-500",
  green: "text-emerald-500",
  teal: "text-teal-500",
  blue: "text-blue-500",
  violet: "text-violet-500",
  pink: "text-pink-500",
};

/** Папки человека деревом: родитель, затем его вложенные, с глубиной для отступа. */
export function folderTree<T extends { id: string; parent_id: string | null; leaf: string }>(
  folders: readonly T[],
): { folder: T; depth: number }[] {
  const ids = new Set(folders.map((item) => item.id));
  const children = new Map<string | null, T[]>();
  for (const folder of folders) {
    const parent = folder.parent_id !== null && ids.has(folder.parent_id) ? folder.parent_id : null;
    children.set(parent, [...(children.get(parent) ?? []), folder]);
  }
  const ordered: { folder: T; depth: number }[] = [];
  const walk = (parent: string | null, depth: number) => {
    const level = (children.get(parent) ?? []).toSorted((a, b) => a.leaf.localeCompare(b.leaf));
    for (const folder of level) {
      ordered.push({ folder, depth });
      walk(folder.id, depth + 1);
    }
  };
  walk(null, 0);
  return ordered;
}

/** Папка и все вложенные в неё: в них нельзя перенести саму папку. */
export function folderWithInside(
  folders: readonly { id: string; parent_id: string | null }[],
  id: string,
): Set<string> {
  const found = new Set([id]);
  let grew = true;
  while (grew) {
    grew = false;
    for (const folder of folders) {
      if (folder.parent_id !== null && found.has(folder.parent_id) && !found.has(folder.id)) {
        found.add(folder.id);
        grew = true;
      }
    }
  }
  return found;
}
