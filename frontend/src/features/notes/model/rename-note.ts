import { toast } from "sonner";

import { notesApi } from "../api/notes-api";
import { patchCard, refreshLibraries } from "./library-resource";
import { patchMeeting, refreshMeeting } from "./meeting-resource";
import { describeNoteError } from "./problem-words";
import type { NotesWords } from "./words";

/** Переименовывает встречу: заголовок и карточка меняются сразу, сбой возвращает прежнее имя. */
export async function renameNote(noteId: string, title: string, words: NotesWords) {
  patchMeeting(noteId, (page) => ({ ...page, title }));
  patchCard(noteId, (card) => ({ ...card, title }));
  try {
    const saved = await notesApi.rename(noteId, title);
    patchMeeting(noteId, (page) => ({ ...page, title: saved.title }));
    patchCard(noteId, (card) => ({ ...card, title: saved.title }));
  } catch (error) {
    toast.error(describeNoteError(error, words));
    void refreshMeeting(noteId);
    refreshLibraries();
  }
}
