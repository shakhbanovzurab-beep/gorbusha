import { cn } from "cn";
import { ChevronLeft, Lock, Phone, Pin, Video } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";

import type { Chat } from "../domain/types";
import { useCallStore } from "../model/call";
import { hasCallTransport } from "../model/call-transport";
import { ChatAvatar } from "./chat-avatar";

/** The open conversation's header: who it is, whether they are online, and a real call link. */
export function ChatHeader({ chat, onBack }: { chat: Chat; onBack: () => void }) {
  const status = useCallStore((state) => state.status);
  const start = useCallStore((state) => state.start);
  const call = (media: "audio" | "video") => {
    if (!hasCallTransport()) {
      toast.error("Нет соединения с сообщениями");
      return;
    }
    void start(chat, media);
  };

  return (
    <header className="flex h-16 shrink-0 items-center gap-3 border-b bg-background ps-3 pe-4 sm:ps-4 sm:pe-6">
      <Button type="button" variant="ghost" size="icon-sm" onClick={onBack} className="lg:hidden" aria-label="Назад">
        <ChevronLeft />
      </Button>
      <ChatAvatar
        name={chat.name}
        online={chat.online && !chat.blocked}
        src={chat.avatarUrl}
        className="size-11 text-sm"
      />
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
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Позвонить: ${chat.name}`}
              disabled={status !== "idle"}
            >
              <Phone />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={() => call("audio")}>
              <Phone />
              Аудиозвонок
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => call("video")}>
              <Video />
              Видеозвонок
            </DropdownMenuItem>
            {chat.phone ? (
              <DropdownMenuItem asChild>
                <a href={`tel:${chat.phone.replace(/[^\d+]/g, "")}`}>Позвонить по телефону</a>
              </DropdownMenuItem>
            ) : null}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </header>
  );
}
