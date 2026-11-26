"use client";

import { usePathname } from "@/lib/navigation";

import { notesRoot } from "../domain/notes-href";

/** The notes section of the panel the person is in: `/app/meetings` or `/store/meetings`. */
export function useNotesBase(): string {
  return notesRoot(usePathname());
}
