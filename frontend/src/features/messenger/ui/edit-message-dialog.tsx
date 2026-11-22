"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";

import type { Message } from "../domain/types";

/** The form is mounted per message, so its text always starts from the message being edited. */
function EditMessageForm({
  message,
  onOpenChange,
  onSave,
}: {
  message: Message;
  onOpenChange: (open: boolean) => void;
  onSave: (text: string) => void;
}) {
  const [text, setText] = useState(message.kind === "text" ? message.text : "");

  return (
    <>
      <DialogHeader>
        <DialogTitle>Изменить сообщение</DialogTitle>
        <DialogDescription>Изменения увидят участники переписки.</DialogDescription>
      </DialogHeader>
      <Textarea
        value={text}
        onChange={(event) => setText(event.target.value)}
        rows={4}
        autoFocus
        aria-label="Текст сообщения"
      />
      <DialogFooter>
        <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
          Отмена
        </Button>
        <Button type="button" disabled={!text.trim()} onClick={() => onSave(text.trim())}>
          Сохранить
        </Button>
      </DialogFooter>
    </>
  );
}

/** Edits a text message in place, like Telegram's edit dialog. */
export function EditMessageDialog({
  message,
  onOpenChange,
  onSave,
}: {
  message: Message | null;
  onOpenChange: (open: boolean) => void;
  onSave: (text: string) => void;
}) {
  return (
    <Dialog open={message !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        {message ? (
          <EditMessageForm key={message.id} message={message} onOpenChange={onOpenChange} onSave={onSave} />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
