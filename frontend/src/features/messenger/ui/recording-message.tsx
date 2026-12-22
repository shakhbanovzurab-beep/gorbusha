import { useState } from "react";

import { cn } from "cn";

import { hasReactions } from "../domain/reactions";
import type { Message } from "../domain/types";
import { AudioPlayer } from "./audio-player";
import { TranscriptButton, TranscriptText } from "./transcript-toggle";
import { useTranscript } from "./use-transcript";
import { VideoNote } from "./video-note";

type Recording<K extends "audio" | "videoNote"> = Extract<Message, { kind: K }>;

/** A stored message's id; a bubble still sending has none to transcribe. */
const storedId = (message: Message) => (message.seq === undefined ? undefined : message.id);

const progressOf = (message: Message) => (message.uploading ? (message.uploadProgress ?? 0) : null);

/** A voice message: the player, the «→A» square and, when opened, its text. */
export function VoiceMessage({ message, mine }: { message: Recording<"audio">; mine: boolean }) {
  const transcript = useTranscript(storedId(message), message.transcript);
  return (
    <div className="flex flex-col">
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">
          <AudioPlayer
            messageId={storedId(message)}
            url={message.url}
            waveform={message.waveform}
            seconds={message.duration}
            onDark={!mine}
            uploadProgress={progressOf(message)}
          />
        </div>
        {storedId(message) ? <TranscriptButton state={transcript} onDark={!mine} /> : null}
      </div>
      {transcript.open ? <TranscriptText text={message.transcript} className="px-0.5" /> : null}
    </div>
  );
}

/** A video note: the circle, the «→A» square beside it and, when opened, its text below. */
export function VideoNoteMessage({ message, mine }: { message: Recording<"videoNote">; mine: boolean }) {
  const transcript = useTranscript(storedId(message), message.transcript);
  const [playing, setPlaying] = useState(false);
  // С реакцией кружок лежит в оболочке: кнопка не выходит за её край и берёт её цвета.
  const shelled = hasReactions(message);
  return (
    <div className={cn("flex flex-col gap-1.5", mine ? "items-end" : "items-start")}>
      <div className="relative">
        <VideoNote
          messageId={storedId(message)}
          url={message.url}
          seconds={message.duration}
          uploadProgress={progressOf(message)}
          mine={mine}
          onPlayingChange={setPlaying}
        />
        {storedId(message) && !playing ? (
          // «→A» у верхнего края круга со стороны середины экрана; во время воспроизведения скрыта.
          <div
            className={cn(
              "absolute top-0 z-30",
              mine ? "-start-4" : "-end-4",
              shelled && (mine ? "-start-1" : "-end-1"),
            )}
          >
            <TranscriptButton state={transcript} onDark={shelled && !mine} />
          </div>
        ) : null}
      </div>
      {transcript.open ? (
        <TranscriptText
          text={message.transcript}
          className="max-w-72 rounded-2xl bg-card px-3 py-2 text-foreground shadow-xs ring-1 ring-border"
        />
      ) : null}
    </div>
  );
}
