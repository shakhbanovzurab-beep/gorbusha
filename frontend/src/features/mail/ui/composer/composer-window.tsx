"use client";

import { type DragEvent, useState } from "react";

import { cn } from "cn";
import { Maximize2, Minimize2, Minus, X } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { joinQuote, splitQuote } from "../../domain/compose";
import { composer, useComposer } from "../../model/composer-store";
import { useAttachments } from "../../model/use-attachments";
import { saveDraft } from "../../model/use-draft-sync";
import { ComposerFields } from "./composer-fields";
import { ComposerFooter } from "./composer-footer";
import { FilesStrip } from "./files-strip";
import { MailEditor } from "./mail-editor";
import { QuotePreview } from "./quote-preview";

/**
 * Окно письма поверх почты, как в Timeweb: свернуть, развернуть, закрыть. Закрытие сохраняет черновик — продолжить
 * можно из «Черновиков». Файлы можно бросить на окно целиком.
 */
export function ComposerWindow() {
  const t = useTranslations("mailCompose.compose");
  const view = useComposer((state) => state.window);
  const draftId = useComposer((state) => state.draftId);
  const html = useComposer((state) => state.body.html);
  const { attach } = useAttachments();
  const [dragging, setDragging] = useState(false);
  if (!view || !draftId) return null;

  const { own, quote } = splitQuote(html);
  const close = () => {
    void saveDraft().catch(() => undefined);
    composer.reset();
  };
  const drop = (event: DragEvent<HTMLDialogElement>) => {
    event.preventDefault();
    setDragging(false);
    void attach([...event.dataTransfer.files]);
  };

  if (view === "minimized")
    return (
      <div className="fixed end-4 bottom-0 z-40 flex w-72 max-w-[calc(100vw-2rem)] items-center gap-1 rounded-t-lg border bg-background px-3 pt-2 pb-[calc(0.5rem+var(--safe-bottom))] shadow-lg">
        <button
          type="button"
          className="flex-1 truncate text-start font-medium text-sm"
          onClick={() => composer.setWindow("open")}
        >
          {t("title")}
        </button>
        <Button variant="ghost" size="icon-xs" onClick={close} aria-label={t("close")}>
          <X />
        </Button>
      </div>
    );

  return (
    <dialog
      open
      aria-label={t("title")}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
      className={cn(
        "fixed z-40 m-0 flex max-h-none max-w-none flex-col overflow-hidden border bg-background p-0 text-foreground shadow-2xl",
        view === "maximized"
          ? "inset-4 rounded-xl"
          : "inset-0 h-dvh w-full pt-(--safe-top) pb-[max(var(--safe-bottom),var(--keyboard-inset))] sm:inset-auto sm:end-6 sm:bottom-0 sm:h-[70dvh] sm:w-[40rem] sm:rounded-t-xl sm:py-0",
      )}
    >
      <header className="flex items-center gap-1 border-b px-3 py-2">
        <h2 className="flex-1 font-medium text-sm">{t("title")}</h2>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => composer.setWindow("minimized")}
          aria-label={t("minimize")}
        >
          <Minus />
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          className="hidden sm:inline-flex"
          onClick={() => composer.setWindow(view === "maximized" ? "open" : "maximized")}
          aria-label={view === "maximized" ? t("restore") : t("maximize")}
        >
          {view === "maximized" ? <Minimize2 /> : <Maximize2 />}
        </Button>
        <Button variant="ghost" size="icon-sm" onClick={close} aria-label={t("close")}>
          <X />
        </Button>
      </header>
      <ComposerFields />
      <MailEditor
        key={draftId}
        initial={own}
        onChange={(next, text) =>
          composer.edit({ html: joinQuote(next, splitQuote(composer.state().body.html).quote), text })
        }
      />
      {quote ? <QuotePreview html={quote} /> : null}
      <FilesStrip />
      <ComposerFooter />
      {dragging ? (
        <div className="pointer-events-none absolute inset-0 grid place-items-center bg-primary/10 font-medium text-primary text-sm">
          {t("dropFiles")}
        </div>
      ) : null}
    </dialog>
  );
}
