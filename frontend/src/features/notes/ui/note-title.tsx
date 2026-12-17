"use client";

import { useState } from "react";

import { Pencil } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { renameNote } from "../model/rename-note";

interface NoteTitleProps {
  readonly noteId: string;
  readonly title: string;
  readonly manageable: boolean;
}

/** Заголовок заметки; тот, кто может менять встречу, переименовывает её здесь. */
export function NoteTitle({ noteId, title, manageable }: NoteTitleProps) {
  const t = useTranslations("notesNote");
  const notes = useTranslations("notes");
  const common = useTranslations("common");
  const [open, setOpen] = useState(false);

  return (
    <div className="flex min-w-0 items-start gap-1.5">
      <h1 id="note-title" dir="auto" className="min-w-0 break-words text-2xl leading-tight tracking-tight">
        {title}
      </h1>
      {manageable ? (
        <Button
          variant="ghost"
          size="icon-sm"
          className="-mt-0.5 shrink-0 text-muted-foreground"
          aria-label={t("title.rename")}
          title={t("title.rename")}
          onClick={() => setOpen(true)}
        >
          <Pencil />
        </Button>
      ) : null}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-md">
          <form
            className="flex flex-col gap-4"
            action={(formData) => {
              const next = String(formData.get("title") ?? "").trim();
              if (!next) return;
              if (next !== title) void renameNote(noteId, next, notes);
              setOpen(false);
            }}
          >
            <DialogHeader>
              <DialogTitle>{t("title.renameTitle")}</DialogTitle>
            </DialogHeader>
            <div className="flex flex-col gap-2">
              <Label htmlFor="note-title-input">{t("title.nameLabel")}</Label>
              <Input
                id="note-title-input"
                name="title"
                defaultValue={title}
                required
                maxLength={256}
                autoComplete="off"
                autoFocus
                dir="auto"
                onFocus={(event) => event.currentTarget.select()}
              />
            </div>
            <DialogFooter>
              <DialogClose asChild>
                <Button type="button" variant="outline">
                  {common("actions.cancel")}
                </Button>
              </DialogClose>
              <Button type="submit">{common("actions.save")}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
