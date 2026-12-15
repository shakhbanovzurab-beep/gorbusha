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
