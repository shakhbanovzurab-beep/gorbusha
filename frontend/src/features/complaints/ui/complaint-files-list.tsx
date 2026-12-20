"use client";

import { FileText, X } from "lucide-react";

import { Button } from "@/components/ui/button";

import { human, MAX_FILES } from "./complaint-files";

/** Доказательства жалобы: имя, размер и удаление; счётчик файлов и общий размер. */
export function ComplaintFilesList({
  files,
  total,
  onRemove,
}: {
  files: File[];
  total: number;
  onRemove: (file: File) => void;
}) {
  if (files.length === 0) return null;
  return (
    <>
      <ul className="flex flex-col gap-1.5">
        {files.map((file) => (
          <li
            key={`${file.name}-${file.size}-${file.lastModified}`}
            className="flex items-center gap-2 rounded-md bg-muted/60 px-2.5 py-1.5 text-sm"
          >
            <FileText className="size-4 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate" dir="auto">
              {file.name}
            </span>
            <span className="shrink-0 text-muted-foreground text-xs tabular-nums">{human(file.size)}</span>
            <Button
              type="button"
              size="icon-sm"
              variant="ghost"
              aria-label={`Убрать ${file.name}`}
              onClick={() => onRemove(file)}
            >
              <X />
            </Button>
          </li>
        ))}
      </ul>
      <p className="text-muted-foreground text-xs tabular-nums">
        {files.length} из {MAX_FILES} · {human(total)}
      </p>
    </>
  );
}
