export type NotesView = "timeline" | "grid" | "list";

export function parseNotesView(value: unknown): NotesView {
  return value === "grid" || value === "list" ? value : "timeline";
}

/** The meetings section of each panel: the notes library lives in both. */
export const NOTES_ROOT = "/app/meetings";
export const STORE_NOTES_ROOT = "/store/meetings";

/** The notes of the panel the person is in, from the address they are on. */
export function notesRoot(pathname: string): string {
  return pathname === "/store" || pathname.startsWith("/store/") ? STORE_NOTES_ROOT : NOTES_ROOT;
}

/** Builds a Notes library URL that keeps the folder filter and the chosen layout together. */
/** The Notes library is a view of Meetings now; `layout` keeps the note layout apart from the view. */
export function buildNotesHref({
  folder,
  view,
  base = NOTES_ROOT,
}: {
  folder?: string;
  view: NotesView;
  base?: string;
}) {
  const params = new URLSearchParams({ view: "notes" });
  if (folder) params.set("folder", folder);
  if (view !== "timeline") params.set("layout", view);
  return `${base}?${params.toString()}`;
}

export const noteDetailHref = (id: string, base = NOTES_ROOT) => `${base}/notes/${encodeURIComponent(id)}`;
