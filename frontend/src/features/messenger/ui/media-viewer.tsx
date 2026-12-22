import { X } from "lucide-react";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";

import type { MediaItem } from "../domain/types";

/** Full-screen preview for a photo or a video. */
export function MediaViewer({ media, onClose }: { media: MediaItem | null; onClose: () => void }) {
  return (
    <Dialog
      open={media !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent
        showCloseButton={false}
        data-dialog-place="self"
        className="max-w-[calc(100%-2rem)] border-0 bg-black/95 p-2 ring-0 sm:max-w-4xl"
      >
        <DialogTitle className="sr-only">{media?.name ?? "Медиа"}</DialogTitle>
        <DialogDescription className="sr-only">Просмотр вложения</DialogDescription>
        {media?.kind === "image" ? (
          <img src={media.url} alt={media.name} className="max-h-[82vh] w-full object-contain" />
        ) : null}
        {media?.kind === "video" ? (
          // biome-ignore lint/a11y/useMediaCaption: видео из переписки приходит без субтитров.
          <video
            src={media.url}
            controls
            playsInline
            // Открыли нажатием, поэтому звук разрешён; откажет браузер — остаётся кнопка плеера.
            onLoadedMetadata={(event) => void event.currentTarget.play().catch(() => undefined)}
            className="max-h-[82vh] w-full rounded-lg"
          />
        ) : null}
        <button
          type="button"
          onClick={onClose}
          aria-label="Закрыть"
          className="absolute top-3 right-3 flex size-11 items-center justify-center rounded-full bg-black/60 text-white transition-colors hover:bg-black/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
        >
          <X className="size-5" aria-hidden="true" />
        </button>
      </DialogContent>
    </Dialog>
  );
}
