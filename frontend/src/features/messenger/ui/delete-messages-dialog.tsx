import { useId, useState } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Checkbox } from "@/components/ui/checkbox";

import type { Message } from "../domain/types";
import { messagesWord } from "./format";

function questionOf(count: number): string {
  return count === 1 ? "Удалить это сообщение?" : `Удалить ${count} ${messagesWord(count)}?`;
}

/** У кого пропадёт сообщение: чужое остаётся у того, кто его написал. */
function consequenceOf(own: number, foreign: number, peerName: string): string {
  if (foreign === 0) return "Вернуть будет нельзя.";
  if (own === 0) return `Удалится только у вас. У «${peerName}» останется.`;
  return `Сообщения от «${peerName}» удалятся только у вас.`;
}

/** Своё удаляется у себя или у обоих, чужое — только у себя. Вернуть нельзя, поэтому переспрашивается. */
export function DeleteMessagesDialog({
  messages,
  peerName,
  onCancel,
  onConfirm,
}: {
  messages: readonly Message[];
  peerName: string;
  onCancel: () => void;
  onConfirm: (forEveryone: boolean) => void;
}) {
  const [forEveryone, setForEveryone] = useState(true);
  const checkbox = useId();
  const own = messages.filter((message) => message.from === "me").length;
  const foreign = messages.length - own;

  return (
    <AlertDialog open onOpenChange={(open) => (open ? undefined : onCancel())}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{questionOf(messages.length)}</AlertDialogTitle>
          <AlertDialogDescription className={foreign === 0 ? "sr-only" : undefined}>
            {consequenceOf(own, foreign, peerName)}
          </AlertDialogDescription>
        </AlertDialogHeader>
        {own > 0 ? (
          <label htmlFor={checkbox} className="flex cursor-pointer items-center gap-3 py-1 text-sm">
            <Checkbox
              id={checkbox}
              checked={forEveryone}
              onCheckedChange={(checked) => setForEveryone(checked === true)}
            />
            <span className="min-w-0 break-words">
              {foreign === 0 ? "Также удалить для" : "Мои также удалить для"} {peerName}
            </span>
          </label>
        ) : null}
        <AlertDialogFooter>
          <AlertDialogCancel>Отмена</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={() => onConfirm(own > 0 && forEveryone)}>
            Удалить
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
