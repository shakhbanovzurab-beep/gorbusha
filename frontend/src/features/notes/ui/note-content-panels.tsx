"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { LoadError } from "@/components/feedback";
import { Skeleton } from "@/components/ui/skeleton";

import type { MeetingPage } from "../domain/meeting-page";
import { retryMindMap, retryTranscript, transcriptLinesOf, useMindMap, useTranscript } from "../model/meeting-content";
import { NoteMindMap } from "./note-mind-map";
import { RenameSpeakerDialog, type SpeakerTarget } from "./rename-speaker-dialog";
import { SpeakerStats } from "./speaker-stats";
import { TranscriptSearch } from "./transcript-search";
import { useVoiceName } from "./use-voice-name";

// Каркас вкладки, пока её данные едут: несколько строк, как у реплик.
function PanelSkeleton() {
  return (
    <div className="flex flex-col gap-5" aria-busy="true">
      {[0, 1, 2, 3].map((row) => (
        <div key={row} className="flex gap-3">
          <Skeleton className="size-6 rounded-full" />
          <div className="flex flex-1 flex-col gap-2">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-4 w-full" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** Вкладка расшифровки: вся встреча, кто сколько говорил и поиск по репликам. */
export function TranscriptPanel({ note, moment }: { readonly note: MeetingPage; readonly moment?: number }) {
  const t = useTranslations("notesNote");
  const state = useTranscript(note.id);
  const voiceName = useVoiceName();
  const [renaming, setRenaming] = useState<Omit<SpeakerTarget, "name"> | null>(null);
  if (state.status === "loading") return <PanelSkeleton />;
  if (state.status === "error")
    return (
      <LoadError
        title={t("transcript.loadFailed")}
        message={state.message}
        onRetry={() => void retryTranscript(note.id)}
      />
    );
  if (state.data.length === 0) return <p className="text-muted-foreground text-sm">{t("transcript.empty")}</p>;
  const lines = transcriptLinesOf(state.data, note.speakers, voiceName(note.owned));
  const renamable = note.manageable
    ? [
        ...new Set(
          lines.flatMap((line) => (line.speakerIdx === null || line.speakerIdx === undefined ? [] : [line.speakerIdx])),
        ),
      ]
    : [];
  const openRename =
    renamable.length > 0
      ? (target: { readonly idx: number; readonly label: string }) => {
          if (renamable.includes(target.idx)) setRenaming({ idx: target.idx, label: target.label });
        }
      : undefined;
  const speaker = renaming
    ? {
        ...renaming,
        name: note.speakers.find((item) => item.idx === renaming.idx)?.name ?? null,
      }
    : null;
  return (
    <div className="flex flex-col gap-6">
      <SpeakerStats
        note={{ transcript: lines, durationMinutes: note.durationMinutes }}
        onRename={openRename}
        renamable={renamable}
      />
      <TranscriptSearch lines={lines} moment={moment} onRenameSpeaker={openRename} />
      <RenameSpeakerDialog noteId={note.id} speaker={speaker} onClose={() => setRenaming(null)} />
    </div>
  );
}

/** Вкладка карты: темы встречи деревом; без записей Leo карты ещё нет. */
export function MindMapPanel({ noteId, title }: { readonly noteId: string; readonly title: string }) {
  const t = useTranslations("notesNote");
  const state = useMindMap(noteId);
  if (state.status === "loading") return <PanelSkeleton />;
  if (state.status === "error")
    return (
      <LoadError title={t("mindMap.loadFailed")} message={state.message} onRetry={() => void retryMindMap(noteId)} />
    );
  if (state.data === null) return <p className="text-muted-foreground text-sm">{t("mindMap.none")}</p>;
  return <NoteMindMap root={state.data} title={title} />;
}
