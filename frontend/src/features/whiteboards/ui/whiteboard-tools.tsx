"use client";

import { type RefObject, useEffect, useState } from "react";

import { exportToBlob, serializeAsJSON } from "@excalidraw/excalidraw";
import type { BinaryFiles, ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import { CircleHelp, Download, Image as ImageIcon, Maximize, Minimize } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function WhiteboardTools({
  editor,
  title,
  save,
  container,
}: {
  editor: ExcalidrawImperativeAPI | null;
  title: string;
  save: string;
  container: RefObject<HTMLElement | null>;
}) {
  const t = useTranslations("whiteboards");
  const [busy, setBusy] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);

  useEffect(() => {
    const onChange = () => {
      setFullscreen(document.fullscreenElement === container.current);
      editor?.refresh();
    };
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, [container, editor]);

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await container.current?.requestFullscreen();
    } catch {
      // The browser refused full screen; the board stays as it is.
    }
  };

  const scene = () => {
    if (!editor) return null;
    return {
      elements: editor.getSceneElements(),
      appState: editor.getAppState(),
      files: editor.getFiles() as BinaryFiles,
    };
  };

  const png = () => {
    const found = scene();
    if (!found) return;
    setBusy(true);
    void exportToBlob({ ...found, mimeType: "image/png" })
      .then((blob: Blob) => download(blob, `${title || "board"}.png`))
      .finally(() => setBusy(false));
  };

  const json = () => {
    const found = scene();
    if (!found) return;
    download(
      new Blob([serializeAsJSON(found.elements, found.appState, found.files, "local")], {
        type: "application/json",
      }),
      `${title || "board"}.json`,
    );
  };

  return (
    <div className="flex max-w-[calc(100vw-1rem)] flex-wrap items-center justify-end gap-1.5 sm:gap-2">
      <span className="text-muted-foreground text-xs">{save}</span>
      <Button variant="outline" size="sm" disabled={busy} onClick={png}>
        <ImageIcon data-icon="inline-start" />
        PNG
      </Button>
      <Button variant="outline" size="sm" onClick={json}>
        <Download data-icon="inline-start" />
        JSON
      </Button>
      <Button
        variant="outline"
        size="icon-sm"
        aria-label={t(fullscreen ? "exitFullscreen" : "fullscreen")}
        title={t(fullscreen ? "exitFullscreen" : "fullscreen")}
        onClick={() => void toggleFullscreen()}
      >
        {fullscreen ? <Minimize /> : <Maximize />}
      </Button>
      <Button
        variant="outline"
        size="icon-sm"
        aria-label={t("help")}
        title={t("help")}
        onClick={() => editor?.updateScene({ appState: { openDialog: { name: "help" } } })}
      >
        <CircleHelp />
      </Button>
    </div>
  );
}
