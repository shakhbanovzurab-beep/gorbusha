"use client";

import { Forward } from "lucide-react";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

import type { Chat, Message } from "../domain/types";
import { ChatAvatar } from "./chat-avatar";

/** Chooses where to forward one message or a whole selection. */
export function ForwardDialog({
  messages,
  chats,
  onClose,
  onForward,
}: {
  messages: Message[] | null;
  chats: Chat[];
  onClose: () => void;
  onForward: (targetId: string) => void;
}) {
  const count = messages?.length ?? 0;
  const noun = count === 1 ? "сообщение" : count >= 2 && count <= 4 ? "сообщения" : "сообщений";

  return (
    <Dialog open={count > 0} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Переслать {count === 1 ? "сообщение" : `${count} сообщений`}</DialogTitle>
          <DialogDescription>Выберите чат, в который нужно переслать.</DialogDescription>
        </DialogHeader>
        <div className="-mx-1 flex max-h-[55vh] flex-col gap-1 overflow-y-auto px-1">
          {chats.length === 0 ? (
            <p className="px-2 py-6 text-center text-muted-foreground text-sm">Нет других чатов</p>
          ) : (
            chats.map((chat) => (
              <button
                key={chat.id}
                type="button"
                onClick={() => onForward(chat.id)}
                className="flex items-center gap-3 rounded-xl px-2.5 py-2 text-start transition-colors hover:bg-muted"
              >
                <ChatAvatar name={chat.name} online={chat.online && !chat.blocked} src={chat.avatarUrl} />
                <span className="min-w-0 flex-1 truncate font-medium text-sm">{chat.name}</span>
                <Forward className="size-4 text-muted-foreground" aria-hidden="true" />
              </button>
            ))
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
