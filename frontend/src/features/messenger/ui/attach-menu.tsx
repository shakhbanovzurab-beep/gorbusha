import { useRef, useState } from "react";

import type { LucideIcon } from "lucide-react";
import { FileText, Image as ImageIcon, MapPin, Paperclip } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { lazyComponent } from "@/lib/lazy-component";

import type { MessageContent } from "../domain/types";
import type { FileKind } from "./use-pending-files";

// Карта грузится, только когда её открыли.
const LocationPicker = lazyComponent(() => import("./location-picker").then((module) => module.LocationPicker));

/** The paperclip menu: photo or video, document and location. */
export function AttachMenu({
  onFiles,
  onLocation,
}: {
  /** `document` — отправить как файл, без сжатия и просмотра. */
  onFiles: (files: Iterable<File>, as?: FileKind) => void;
  /** Место, выбранное на карте. */
  onLocation: (place: Extract<MessageContent, { kind: "location" }>) => void;
}) {
  const [open, setOpen] = useState(false);
  const [placing, setPlacing] = useState(false);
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
          <AttachItem icon={MapPin} label="Геопозиция" onClick={() => choose(() => setPlacing(true))} />
        </PopoverContent>
      </Popover>

      <input ref={pictures} type="file" accept="image/*,video/*" multiple hidden onChange={(event) => pick(event)} />
      <input ref={documents} type="file" multiple hidden onChange={(event) => pick(event, "document")} />
      {placing ? (
        <LocationPicker
          onClose={() => setPlacing(false)}
          onSend={({ lat, lon, accuracy }) => {
            setPlacing(false);
            onLocation({ kind: "location", lat, lon, accuracy });
          }}
        />
      ) : null}
    </>
  );
}

function AttachItem({ icon: Icon, label, onClick }: { icon: LucideIcon; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-start hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
    >
      <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted">
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <span className="min-w-0 truncate font-medium text-sm">{label}</span>
    </button>
  );
}
