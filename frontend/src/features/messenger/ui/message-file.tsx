import { cn } from "cn";
import { Download, FileText, Play } from "lucide-react";
import { toast } from "sonner";

import type { MediaItem, Message } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { fileSize } from "./format";
import { MessageText } from "./message-text";
import { UploadRing } from "./upload-ring";
import { useFreshLink } from "./use-fresh-link";

type OfKind<K extends Message["kind"]> = Extract<Message, { kind: K }>;

/** Фото или видео: нажатие открывает просмотр, пока байты уходят — кольцо загрузки. */
export function PictureMessage({
  message,
  onOpenMedia,
}: {
  message: OfKind<"image" | "video">;
  onOpenMedia: (item: MediaItem) => void;
}) {
  const refresh = useFreshLink(message.id, message.url);
  const shape = "max-h-80 min-h-24 w-auto min-w-32 max-w-full object-cover";
  return (
    <>
      <button
        type="button"
        aria-label={message.kind === "video" ? `Открыть видео «${message.name}»` : `Открыть фото «${message.name}»`}
        onClick={() => onOpenMedia({ kind: message.kind, url: message.url, name: message.name })}
        className="group relative block overflow-hidden rounded-xl bg-muted ring-1 ring-border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {message.kind === "image" ? (
          <img src={message.url} alt="" decoding="async" onError={refresh} className={shape} />
        ) : (
          <video
            src={`${message.url}#t=0.001`}
            preload="metadata"
            muted
            playsInline
            onError={refresh}
            className={shape}
          />
        )}
        {message.uploading ? (
          <span className="absolute inset-0 flex items-center justify-center bg-black/25">
            <UploadRing progress={message.uploadProgress ?? 0} label="Загрузка файла" className="size-14 text-white" />
          </span>
        ) : message.kind === "video" ? (
          <span className="absolute inset-0 flex items-center justify-center bg-black/15 transition-colors group-hover:bg-black/30">
            <span className="flex size-12 items-center justify-center rounded-full bg-black/50 text-white">
              <Play className="size-5 ps-0.5" aria-hidden="true" />
            </span>
          </span>
        ) : null}
      </button>
      {message.caption ? <MessageText text={message.caption} className="pt-1.5" /> : null}
    </>
  );
}

/** Файл: имя, размер и скачивание по свежей ссылке. */
export function DocumentMessage({ message, onDark }: { message: OfKind<"document">; onDark: boolean }) {
  const chatId = useMessengerStore((state) => state.activeId);
  const refreshMedia = useMessengerStore((state) => state.refreshMedia);
  const download = async (event: React.MouseEvent<HTMLAnchorElement>) => {
    if (message.url.startsWith("blob:")) return;
    event.preventDefault();
    const fresh = await refreshMedia(chatId, message.id).catch(() => null);
    if (fresh === null) {
      toast.error("Файл не скачался", { description: "Проверьте соединение и попробуйте ещё раз" });
      return;
    }
    const link = Object.assign(document.createElement("a"), { href: fresh, download: message.name, rel: "noreferrer" });
    link.click();
  };
  const tint = onDark ? "bg-primary-foreground/15" : "bg-muted";
  return (
    <>
      <a
        href={message.url}
        download={message.name}
        onClick={(event) => void download(event)}
        aria-label={`Скачать «${message.name}», ${fileSize(message.size)}`}
        className="flex min-w-52 items-center gap-2.5 rounded-lg px-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-lg", tint)}>
          {message.uploading ? (
            <UploadRing progress={message.uploadProgress ?? 0} label="Загрузка файла" className="size-9" />
          ) : (
            <FileText className="size-5" aria-hidden="true" />
          )}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-medium">{message.name}</span>
          <span className={cn("block text-xs", onDark ? "text-primary-foreground/75" : "text-muted-foreground")}>
            {fileSize(message.size)}
          </span>
        </span>
        <Download className="size-4 shrink-0 opacity-70" aria-hidden="true" />
      </a>
      {message.caption ? <MessageText text={message.caption} className="pt-1.5" /> : null}
    </>
  );
}
