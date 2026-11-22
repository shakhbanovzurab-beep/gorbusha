import { cn } from "cn";
import { ChevronLeft, Lock, Phone, Pin } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { Chat } from "../domain/types";
import { ChatAvatar } from "./chat-avatar";

/** The open conversation's header: who it is, whether they are online, and a real call link. */
export function ChatHeader({ chat, onBack }: { chat: Chat; onBack: () => void }) {
  return (
    <header className="flex h-16 shrink-0 items-center gap-3 border-b bg-background ps-3 pe-4 sm:ps-4 sm:pe-6">
      <Button type="button" variant="ghost" size="icon-sm" onClick={onBack} className="lg:hidden" aria-label="Назад">
        <ChevronLeft />
      </Button>
      <ChatAvatar name={chat.name} online={chat.online && !chat.blocked} className="size-11 text-sm" />
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-1.5 truncate font-medium">
          <span className="truncate">{chat.name}</span>
          {chat.pinned ? <Pin className="size-3.5 shrink-0 text-muted-foreground" aria-label="Закреплён" /> : null}
        </p>
        <p
          className={cn(
            "flex items-center gap-1 truncate text-xs",
            chat.blocked
              ? "text-destructive"
              : chat.online
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-muted-foreground",
          )}
        >
          {chat.blocked ? <Lock className="size-3" aria-hidden="true" /> : null}
          {chat.blocked ? "заблокирован" : chat.online ? "в сети" : "был(а) недавно"}
        </p>
      </div>
      {chat.blocked ? null : (
        <Button type="button" variant="ghost" size="icon" asChild>
          <a
            href={`tel:${chat.phone.replace(/[^\d+]/g, "")}`}
            aria-label={`Позвонить: ${chat.phone}`}
            title={chat.phone}
          >
            <Phone />
          </a>
        </Button>
      )}
    </header>
  );
}
