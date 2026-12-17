import { toast } from "sonner";

import { contentApi } from "../api/note-content-api";
import { patchMeeting, refreshMeeting } from "./meeting-resource";
import { describeNoteError } from "./problem-words";
import type { NotesWords, NoteWords } from "./words";

type Words = { readonly t: NoteWords; readonly notes: NotesWords };

/** Даёт голосу имя человека: все реплики голоса меняются сразу, сбой возвращает прежнее имя. */
export async function renameSpeaker(noteId: string, idx: number, name: string, { notes }: Words) {
  const clean = name.trim();
  const withName = (value: string | null) =>
    patchMeeting(noteId, (page) => {
      const has = page.speakers.some((speaker) => speaker.idx === idx);
      const speakers = page.speakers.map((speaker) => (speaker.idx === idx ? { ...speaker, name: value } : speaker));
      if (!has) {
        if (speakers.length === 0 && idx !== 0) {
          speakers.push({ idx: 0, role: "owner", name: null, talkMs: 0 });
        }
        speakers.push({ idx, role: idx === 0 ? "owner" : "numbered", name: value, talkMs: 0 });
        speakers.sort((a, b) => a.idx - b.idx);
      }
      return { ...page, speakers };
    });
  withName(clean || null);
  try {
    const saved = await contentApi.renameSpeaker(noteId, idx, clean || null);
    withName(saved.name ?? null);
  } catch (error) {
    toast.error(describeNoteError(error, notes));
    void refreshMeeting(noteId);
  }
}
