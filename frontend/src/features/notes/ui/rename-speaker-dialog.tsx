"use client";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { renameSpeaker } from "../model/rename-speaker";

export interface SpeakerTarget {
  readonly idx: number;
  /** Как голос подписан сейчас — для заголовка и подсказки поля. */
  readonly label: string;
  readonly name: string | null;
}

interface RenameSpeakerDialogProps {
  readonly noteId: string;
  readonly speaker: SpeakerTarget | null;
  readonly onClose: () => void;
}

/** Имя спикеру: одна строка, которой подписываются все реплики его голоса. */
export function RenameSpeakerDialog({ noteId, speaker, onClose }: RenameSpeakerDialogProps) {
  const t = useTranslations("notesNote");
  const notes = useTranslations("notes");
  const common = useTranslations("common");
  const words = { t, notes };

  return (
    <Dialog open={speaker !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-sm">
        {speaker ? (
          <form
            className="flex flex-col gap-4"
            action={(formData) => {
              const name = String(formData.get("name") ?? "").trim();
              if (name !== (speaker.name ?? "")) {
                void renameSpeaker(noteId, speaker.idx, name, words);
              }
              onClose();
            }}
          >
            <DialogHeader>
              <DialogTitle>{t("speakers.renameTitle")}</DialogTitle>
            </DialogHeader>
            <div className="flex flex-col gap-2">
              <Label htmlFor="speaker-name">{t("speakers.nameLabel")}</Label>
              <Input
                id="speaker-name"
                name="name"
                defaultValue={speaker.name ?? ""}
                placeholder={speaker.label}
                maxLength={120}
                autoComplete="off"
                autoFocus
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
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
