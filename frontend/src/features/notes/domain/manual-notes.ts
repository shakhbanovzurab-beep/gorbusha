import type { ManualNotes } from "./types";

/** GET и PUT /v1/notes/{id}/my-notes; null, пока человек ничего не написал. */
export interface MyNotesResponse {
  notes: ManualNotes | null;
}
