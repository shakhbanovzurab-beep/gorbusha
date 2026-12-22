import { useRef, useState } from "react";

import type { LucideIcon } from "lucide-react";
import { CircleUserRound, FileText, Image as ImageIcon, Loader2, MapPin, Paperclip } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import type { FileKind } from "./use-pending-files";

/** The paperclip menu: photo or video, document, a video note and the current location. */
export function AttachMenu({
  locating,
  onFiles,
  onVideoNote,
  onLocation,
}: {
  locating: boolean;
  /** `document` — отправить как файл, без сжатия и просмотра. */
  onFiles: (files: Iterable<File>, as?: FileKind) => void;
  onVideoNote: () => void;
  onLocation: () => void;
}) {
  const [open, setOpen] = useState(false);
  const pictures = useRef<HTMLInputElement>(null);
  const documents = useRef<HTMLInputElement>(null);

  const choose = (action: () => void) => {
    setOpen(false);
    action();
  };
  const pick = (event: React.ChangeEvent<HTMLInputElement>, as?: FileKind) => {
    onFiles([...(event.target.files ?? [])], as);
    // Тот же файл можно выбрать ещё раз.
    event.target.value = "";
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
          <AttachItem icon={ImageIcon} label="Фото или видео" onClick={() => choose(() => pictures.current?.click())} />
          <AttachItem icon={FileText} label="Документ" onClick={() => choose(() => documents.current?.click())} />
          <AttachItem icon={CircleUserRound} label="Видеосообщение" onClick={() => choose(onVideoNote)} />
          <AttachItem
            icon={locating ? Loader2 : MapPin}
            label={locating ? "Определяем место…" : "Геопозиция"}
            spinning={locating}
            disabled={locating}
            onClick={() => choose(onLocation)}
          />
        </PopoverContent>
      </Popover>

      <input ref={pictures} type="file" accept="image/*,video/*" multiple hidden onChange={(event) => pick(event)} />
      <input ref={documents} type="file" multiple hidden onChange={(event) => pick(event, "document")} />
    </>
  );
}

function AttachItem({
  icon: Icon,
  label,
  spinning,
  disabled,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  spinning?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-start hover:bg-muted focus-visible:bg-muted focus-visible:outline-none disabled:opacity-60"
    >
      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted">
        <Icon className={spinning ? "size-4 animate-spin" : "size-4"} aria-hidden="true" />
      </span>
      <span className="min-w-0 truncate font-medium text-sm">{label}</span>
    </button>
  );
}
