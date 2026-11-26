import { cn } from "cn";
import { Download, FileText, Phone, Play, Video } from "lucide-react";

import type { MediaItem, Message } from "../domain/types";
import { AudioPlayer } from "./audio-player";
import { duration as durationLabel, fileSize } from "./format";
import { LocationCard } from "./location-card";
import { VideoNote } from "./video-note";

/** The body of a message by kind: text, photo, video, file, voice, video note or location. */
export function MessageContent({
  message,
  mine,
  onOpenMedia,
}: {
  message: Message;
  mine: boolean;
  onOpenMedia: (item: MediaItem) => void;
}) {
  if (message.kind === "text") return <p className="whitespace-pre-wrap break-words px-0.5">{message.text}</p>;

  if (message.kind === "image") {
    return (
      <button
        type="button"
        onClick={() => onOpenMedia({ kind: "image", url: message.url, name: message.name })}
        className="block overflow-hidden rounded-xl ring-1 ring-border"
      >
        <img src={message.url} alt={message.name} loading="lazy" className="max-h-72 w-auto max-w-full object-cover" />
      </button>
    );
  }

  if (message.kind === "video") {
    return (
      <button
        type="button"
        aria-label={`Открыть видео «${message.name}»`}
        onClick={() => onOpenMedia({ kind: "video", url: message.url, name: message.name })}
        className="group relative block overflow-hidden rounded-xl bg-black ring-1 ring-border"
      >
        <video src={message.url} preload="metadata" muted className="max-h-72 w-auto max-w-full" />
        <span className="absolute inset-0 flex items-center justify-center bg-black/15 transition-colors group-hover:bg-black/30">
          <span className="flex size-12 items-center justify-center rounded-full bg-black/50 text-white">
            <Play className="size-5 ps-0.5" />
          </span>
        </span>
      </button>
    );
  }

  if (message.kind === "audio") {
    return (
      <AudioPlayer
        url={message.url}
        seconds={message.duration}
        onDark={!mine}
        uploading={message.uploading}
        uploadProgress={message.uploadProgress ?? 0}
      />
    );
  }

  if (message.kind === "videoNote") {
    return (
      <VideoNote
        url={message.url}
        seconds={message.duration}
        uploading={message.uploading}
        progress={message.uploadProgress ?? 0}
        mine={mine}
      />
    );
  }

  if (message.kind === "document") {
    return (
      <div className="flex min-w-52 items-center gap-2.5 px-0.5">
        <span
          className={cn(
            "flex size-10 shrink-0 items-center justify-center rounded-lg",
            mine ? "bg-muted" : "bg-primary-foreground/15",
          )}
        >
          <FileText className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{message.name}</p>
          <p className={cn("text-xs", mine ? "text-muted-foreground" : "text-primary-foreground/70")}>
            {fileSize(message.size)}
          </p>
        </div>
        <a
          href={message.url}
          download={message.name}
          aria-label={`Скачать ${message.name}`}
          className={cn(
            "flex size-9 shrink-0 items-center justify-center rounded-full",
            mine ? "bg-muted hover:bg-muted/70" : "bg-primary-foreground/15 hover:bg-primary-foreground/25",
          )}
        >
          <Download className="size-4" />
        </a>
      </div>
    );
  }

  if (message.kind === "location") {
    return <LocationCard lat={message.lat} lon={message.lon} accuracy={message.accuracy} />;
  }

  if (message.kind === "call") {
    const media = message.media === "video" ? "видеозвонок" : "аудиозвонок";
    const label =
      message.status === "missed"
        ? `Пропущенный ${media}`
        : message.status === "declined"
          ? "Звонок отклонён"
          : media.charAt(0).toUpperCase() + media.slice(1);
    return (
      <div className="flex min-w-44 items-center gap-2.5 px-0.5">
        <span
          className={cn(
            "flex size-9 shrink-0 items-center justify-center rounded-full",
            message.status === "missed" ? "bg-red-500/15 text-red-500" : mine ? "bg-muted" : "bg-primary-foreground/15",
          )}
        >
          {message.media === "video" ? <Video className="size-4" /> : <Phone className="size-4" />}
        </span>
        <div className="min-w-0">
          <p className="font-medium">{label}</p>
          {message.status === "ended" ? (
            <p className={cn("text-xs", mine ? "text-muted-foreground" : "text-primary-foreground/70")}>
              {durationLabel(message.duration)}
            </p>
          ) : null}
        </div>
      </div>
    );
  }

  return null;
}
