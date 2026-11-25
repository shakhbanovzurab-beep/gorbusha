export type NotesView = "timeline" | "grid" | "list";

export function parseNotesView(value: unknown): NotesView {
  return value === "grid" || value === "list" ? value : "timeline";
}

/** Builds a Notes library URL that keeps the folder filter and the chosen layout together. */
/** The Notes library is a view of Meetings now; `layout` keeps the note layout apart from the view. */
export function buildNotesHref({ folder, view }: { folder?: string; view: NotesView }) {
  const params = new URLSearchParams({ view: "notes" });
  if (folder) params.set("folder", folder);
  if (view !== "timeline") params.set("layout", view);
  return `/app/meetings?${params.toString()}`;
}

export const noteDetailHref = (id: string) => `/app/meetings/notes/${encodeURIComponent(id)}`;
