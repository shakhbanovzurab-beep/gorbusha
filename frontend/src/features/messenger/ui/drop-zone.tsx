import { type ReactNode, useRef, useState } from "react";

const hasFiles = (transfer: DataTransfer) => transfer.types.includes("Files");

/** Беседа принимает файлы перетаскиванием и вставкой из буфера; оба пути ведут в те же выбранные файлы. */
export function DropZone({
  enabled,
  onFiles,
  children,
}: {
  enabled: boolean;
  onFiles: (files: Iterable<File>) => void;
  children: ReactNode;
}) {
  const [over, setOver] = useState(false);
  // dragenter и dragleave приходят от каждого вложенного элемента: считаем, а не верим последнему.
  const depth = useRef(0);
  const leave = () => {
    depth.current = 0;
    setOver(false);
  };

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: перетаскивание дублирует кнопку «Прикрепить».
    <div
      className="relative flex min-h-0 min-w-0 flex-1 flex-col"
      onDragEnter={(event) => {
        if (!enabled || !hasFiles(event.dataTransfer)) return;
        depth.current += 1;
        setOver(true);
      }}
      onDragLeave={() => {
        depth.current -= 1;
        if (depth.current <= 0) leave();
      }}
      onDragOver={(event) => {
        if (hasFiles(event.dataTransfer)) event.preventDefault();
      }}
      onDrop={(event) => {
        if (!hasFiles(event.dataTransfer)) return;
        event.preventDefault();
        leave();
        if (enabled) onFiles([...event.dataTransfer.files]);
      }}
      onPaste={(event) => {
        // Текст вставляется как обычно; перехватываются только файлы и снимки экрана.
        const files = [...event.clipboardData.files];
        if (!enabled || files.length === 0 || event.clipboardData.types.includes("text/plain")) return;
        event.preventDefault();
        onFiles(files);
      }}
    >
      {children}
      {over ? (
        <div className="pointer-events-none absolute inset-3 z-30 flex items-center justify-center rounded-3xl border-2 border-primary border-dashed bg-background/90 font-medium">
          Отпустите, чтобы прикрепить
        </div>
      ) : null}
    </div>
  );
}
