import { ChevronLeft, EllipsisVertical, Lock, Phone, Pin, Video } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";

import type { Chat } from "../domain/types";
import { startCall } from "../model/call";
import { type CallMedia, useCallStore } from "../model/call-state";
import { iceServers } from "../model/ice-servers";
import { useMessengerStore } from "../model/store";
import { ChatAvatar } from "./chat-avatar";
import { ChatStatus } from "./chat-status";

function CallButtons({ chat }: { chat: Chat }) {
  const calling = useCallStore((state) => state.status !== "idle");
  const call = (media: CallMedia) => ({
    onClick: () => void startCall(chat, media),
    // Доступ к ретранслятору берётся, пока палец ещё идёт к кнопке.
    onPointerEnter: () => void iceServers(),
    disabled: calling,
  });
  return (
    <>
      <Button type="button" variant="ghost" size="icon" aria-label="Аудиозвонок" title="Аудиозвонок" {...call("audio")}>
        <Phone aria-hidden="true" />
      </Button>
      <Button type="button" variant="ghost" size="icon" aria-label="Видеозвонок" title="Видеозвонок" {...call("video")}>
        <Video aria-hidden="true" />
      </Button>
    </>
  );
}

function ChatMenu({ chat }: { chat: Chat }) {
  const togglePin = useMessengerStore((state) => state.togglePin);
  const toggleBlock = useMessengerStore((state) => state.toggleBlock);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button type="button" variant="ghost" size="icon" aria-label="Действия с чатом">
          <EllipsisVertical aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        {chat.phone ? (
          <DropdownMenuItem asChild>
            <a href={`tel:${chat.phone.replace(/[^\d+]/g, "")}`}>
              <Phone />
              {chat.phone}
            </a>
          </DropdownMenuItem>
        ) : null}
        <DropdownMenuItem onSelect={() => togglePin(chat.id)}>
          <Pin />
          {chat.pinned ? "Открепить чат" : "Закрепить чат"}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => toggleBlock(chat.id)}>
          <Lock />
          {chat.blocked ? "Разблокировать" : "Заблокировать"}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The open conversation's header: who it is, whether they are online, and the calls. */
export function ChatHeader({ chat, onBack }: { chat: Chat; onBack: () => void }) {
  return (
    <header className="flex h-16 shrink-0 items-center gap-2 border-b bg-background ps-1 pe-2 sm:gap-3 sm:ps-4 sm:pe-4">
      <Button
        type="button"
        variant="ghost"
        size="icon"
        onClick={onBack}
        className="lg:hidden"
        aria-label="К списку чатов"
      >
        <ChevronLeft aria-hidden="true" />
      </Button>
      <ChatAvatar
        name={chat.name}
        online={chat.online && !chat.blocked}
        src={chat.avatarUrl}
        className="size-10 text-sm"
      />
      <div className="min-w-0 flex-1">
        <h2 className="truncate font-medium text-sm sm:text-base">{chat.name}</h2>
        <ChatStatus chat={chat} />
      </div>
      {chat.blocked ? null : <CallButtons chat={chat} />}
      <ChatMenu chat={chat} />
    </header>
  );
}
