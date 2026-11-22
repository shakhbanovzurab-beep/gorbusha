import { useRef, useState } from "react";

import type { LucideIcon } from "lucide-react";
import { FileText, Image as ImageIcon, Loader2, MapPin, Paperclip, Video } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

type FileKind = "image" | "video" | "document";

/** The paperclip menu: photo, video, document and the current location. */
export function AttachMenu({
  locating,
  onFiles,
  onLocation,
}: {
  locating: boolean;
  onFiles: (files: FileList | null, kind: FileKind) => void;
  onLocation: () => void;
}) {
  const [open, setOpen] = useState(false);
  const imageRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLInputElement>(null);
  const documentRef = useRef<HTMLInputElement>(null);

  const choose = (kind: FileKind) => {
    setOpen(false);
    if (kind === "image") imageRef.current?.click();
    else if (kind === "video") videoRef.current?.click();
    else documentRef.current?.click();
  };

  const pick = (files: FileList | null, kind: FileKind, input: HTMLInputElement | null) => {
    onFiles(files, kind);
    if (input) input.value = "";
  };

  return (
    <>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button type="button" variant="ghost" size="icon-sm" aria-label="Прикрепить" title="Прикрепить">
            <Paperclip />
          </Button>
        </PopoverTrigger>
        <PopoverContent side="top" align="start" className="w-56 p-1.5">
          <AttachItem icon={ImageIcon} label="Фото" hint="JPG, PNG, GIF" onClick={() => choose("image")} />
          <AttachItem icon={Video} label="Видео" hint="MP4, WebM" onClick={() => choose("video")} />
          <AttachItem icon={FileText} label="Документ" hint="любой файл" onClick={() => choose("document")} />
          <AttachItem
            icon={locating ? Loader2 : MapPin}
            label="Геопозиция"
            hint={locating ? "определяем…" : "текущее место"}
            spinning={locating}
            disabled={locating}
            onClick={() => {
              setOpen(false);
              onLocation();
            }}
          />
        </PopoverContent>
      </Popover>

      <input
        ref={imageRef}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(event) => pick(event.target.files, "image", imageRef.current)}
      />
      <input
        ref={videoRef}
        type="file"
        accept="video/*"
        hidden
        onChange={(event) => pick(event.target.files, "video", videoRef.current)}
      />
      <input
        ref={documentRef}
        type="file"
        hidden
        onChange={(event) => pick(event.target.files, "document", documentRef.current)}
      />
    </>
  );
}

function AttachItem({
  icon: Icon,
  label,
  hint,
  spinning,
  disabled,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  hint: string;
  spinning?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-start hover:bg-muted disabled:opacity-60"
    >
      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted">
        <Icon className={spinning ? "size-4 animate-spin" : "size-4"} />
      </span>
      <span className="min-w-0">
        <span className="block font-medium text-sm">{label}</span>
        <span className="block truncate text-muted-foreground text-xs">{hint}</span>
      </span>
    </button>
  );
}
