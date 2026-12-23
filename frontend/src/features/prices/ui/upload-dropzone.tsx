"use client";

import { useRef, useState } from "react";

import { cn } from "cn";
import { UploadCloud } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { PRICE_FILE_ACCEPT } from "@/features/prices/domain/contracts";

/** The drop target of the upload dialog: drag files here, or open the system picker. */
export function UploadDropzone({ onFiles }: { onFiles: (files: File[]) => void }) {
  const t = useTranslations("prices");
  const input = useRef<HTMLInputElement>(null);
  const depth = useRef(0);
  const [dragging, setDragging] = useState(false);

  const drop = (event: React.DragEvent) => {
    event.preventDefault();
    depth.current = 0;
    setDragging(false);
    onFiles([...event.dataTransfer.files]);
  };

  return (
    <section
      aria-label={t("uploadDialog.drop")}
      onDragEnter={(event) => {
        event.preventDefault();
        depth.current += 1;
        setDragging(true);
      }}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={() => {
        depth.current -= 1;
        if (depth.current <= 0) setDragging(false);
      }}
      onDrop={drop}
      className={cn(
        "flex flex-col items-center gap-2 rounded-xl border border-dashed px-6 py-8 text-center transition-colors",
        dragging ? "border-ring bg-muted/60" : "bg-muted/20",
      )}
    >
      <span className="mb-1 flex size-10 items-center justify-center rounded-full bg-background ring-1 ring-foreground/10">
        <UploadCloud className="size-5 text-muted-foreground" aria-hidden="true" />
      </span>
      <p className="font-medium text-sm">{t("uploadDialog.drop")}</p>
      <p className="text-muted-foreground text-xs">{t("uploadDialog.or")}</p>
      <Button type="button" variant="outline" size="sm" onClick={() => input.current?.click()}>
        {t("uploadDialog.choose")}
      </Button>
      <p className="text-muted-foreground text-xs">{t("uploadDialog.formats")}</p>
      <input
        ref={input}
        type="file"
        multiple
        accept={PRICE_FILE_ACCEPT}
        aria-label={t("uploadDialog.choose")}
        className="sr-only"
        tabIndex={-1}
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
    </section>
  );
}
