import { useLoaderData } from "react-router";

import { PageMeta } from "@/app/root/page-meta";
import type { MeetingPage } from "@/features/notes/domain/meeting-page";
import { useMeeting } from "@/features/notes/model/meeting-resource";
import { NoteDetail } from "@/features/notes/ui/note-detail";
import { ShareLinkPanel } from "@/features/notes/ui/share-link-panel";
import { useSearchParams } from "@/lib/navigation";

/** `?t=` — секунда записи, как её передают ссылки «Перейти к моменту». */
const parseMoment = (value: string | null) => {
  const seconds = value === null ? Number.NaN : Number(value);
  return Number.isInteger(seconds) && seconds >= 0 ? seconds : undefined;
};

export function Component() {
  const loaded = useLoaderData<MeetingPage>();
  // Загрузчик положил встречу в её ресурс: дальше страница живёт им — записи и папка обновляются сами.
  const state = useMeeting(loaded.id);
  const note = state.status === "ready" ? state.data : loaded;
  const moment = parseMoment(useSearchParams().get("t"));
  return (
    <>
      <PageMeta title={note.title} />
      <NoteDetail note={note} moment={moment} actions={note.manageable ? <ShareLinkPanel noteId={note.id} /> : null} />
    </>
  );
}
