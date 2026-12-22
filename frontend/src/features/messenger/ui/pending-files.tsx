import { FileText, X } from "lucide-react";

import { fileSize } from "./format";
import type { PendingFile } from "./use-pending-files";

/** Выбранные файлы над полем ввода: видно, что уйдёт, и любой можно убрать. */
export function PendingFiles({ files, onRemove }: { files: readonly PendingFile[]; onRemove: (id: string) => void }) {
  if (files.length === 0) return null;
  return (
    <ul className="mb-2 flex gap-2 overflow-x-auto overscroll-contain pb-1" aria-label="Выбранные файлы">
      {files.map(({ id, file, kind, url }) => (
        <li key={id} className="relative shrink-0">
          {kind === "document" ? (
            <span className="flex h-20 w-44 items-center gap-2 rounded-xl border bg-muted/40 px-3">
              <FileText className="size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
              <span className="min-w-0">
                <span className="line-clamp-2 break-all text-xs">{file.name}</span>
                <span className="text-muted-foreground text-xs">{fileSize(file.size)}</span>
              </span>
            </span>
          ) : kind === "image" ? (
            <img src={url} alt={file.name} className="size-20 rounded-xl border bg-muted object-cover" />
          ) : (
            <video src={url} muted preload="metadata" className="size-20 rounded-xl border bg-black object-cover" />
          )}
          <button
            type="button"
            onClick={() => onRemove(id)}
            aria-label={`Убрать «${file.name}»`}
            className="absolute end-1 top-1 flex size-7 items-center justify-center rounded-full bg-black/60 text-white transition-colors hover:bg-black/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </li>
      ))}
    </ul>
  );
}
