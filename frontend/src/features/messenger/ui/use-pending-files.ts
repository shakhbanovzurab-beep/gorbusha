import { useEffect, useRef, useState } from "react";

import { toast } from "sonner";

export type FileKind = "image" | "video" | "document";

/** Файл, выбранный, но ещё не отправленный: к нему можно дописать подпись или передумать. */
export interface PendingFile {
  id: string;
  file: File;
  kind: FileKind;
  url: string;
}

const MOST = 10;
// Остальные картинки (HEIC, SVG) браузеры показывают не все: они уходят документом.
const PICTURES = new Set(["image/jpeg", "image/png", "image/gif", "image/webp"]);

export function kindOf(file: { type: string }): FileKind {
  if (PICTURES.has(file.type)) return "image";
  return file.type.startsWith("video/") ? "video" : "document";
}

const pending = (file: File, kind: FileKind): PendingFile => {
  // Ссылку отзывает release: при удалении файла, отправке и уходе с экрана.
  // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
  const url = URL.createObjectURL(file);
  return { id: crypto.randomUUID(), file, kind, url };
};

const release = (files: readonly PendingFile[]) => {
  for (const { url } of files) URL.revokeObjectURL(url);
};

export function usePendingFiles() {
  const [files, setFiles] = useState<PendingFile[]>([]);
  const shown = useRef(files);
  useEffect(() => {
    shown.current = files;
  }, [files]);
  useEffect(() => () => release(shown.current), []);

  return {
    files,
    add: (list: Iterable<File>, as?: FileKind) => {
      const picked = [...list];
      const room = MOST - files.length;
      if (picked.length > room) toast.info(`За один раз можно отправить до ${MOST} файлов`);
      const next = picked
        .slice(0, Math.max(0, room))
        .map((file) => pending(file, as === "document" ? as : kindOf(file)));
      if (next.length > 0) setFiles([...files, ...next]);
    },
    remove: (id: string) => {
      release(files.filter((item) => item.id === id));
      setFiles(files.filter((item) => item.id !== id));
    },
    clear: () => {
      release(files);
      setFiles([]);
    },
  };
}
