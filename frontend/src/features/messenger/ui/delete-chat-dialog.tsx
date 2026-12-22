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

import type { Chat } from "../domain/types";

export function DeleteChatDialog({
  chat,
  onCancel,
  onConfirm,
}: {
  chat: Chat | null;
  onCancel: () => void;
  onConfirm: (chat: Chat) => void;
}) {
  return (
    <AlertDialog open={chat !== null} onOpenChange={(open) => (open ? undefined : onCancel())}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Удалить чат?</AlertDialogTitle>
          <AlertDialogDescription>
            Переписка с «{chat?.name}» пропадёт из вашего списка. У собеседника она останется.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Отмена</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={() => (chat ? onConfirm(chat) : undefined)}>
            Удалить
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
