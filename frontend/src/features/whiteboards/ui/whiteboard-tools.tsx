"use client";

import { useState } from "react";

import { exportToBlob, serializeAsJSON } from "@excalidraw/excalidraw";
import type { BinaryFiles, ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import { Download, Image as ImageIcon } from "lucide-react";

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
}: {
  editor: ExcalidrawImperativeAPI | null;
  title: string;
  save: string;
}) {
  const [busy, setBusy] = useState(false);

  const scene = () => {
    if (!editor) return null;
    return {
      elements: editor.getSceneElements(),
      appState: editor.getAppState(),
      files: editor.getFiles() as BinaryFiles,
    };
  };

  const png = async () => {
    const found = scene();
    if (!found) return;
    setBusy(true);
    try {
      const blob = await exportToBlob({ ...found, mimeType: "image/png" });
      download(blob, `${title || "board"}.png`);
    } finally {
      setBusy(false);
    }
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
    <div className="flex items-center gap-2">
      <span className="text-muted-foreground text-xs">{save}</span>
      <Button variant="outline" size="sm" disabled={busy} onClick={() => void png()}>
        <ImageIcon data-icon="inline-start" />
        PNG
      </Button>
      <Button variant="outline" size="sm" onClick={json}>
        <Download data-icon="inline-start" />
        JSON
      </Button>
    </div>
  );
}
