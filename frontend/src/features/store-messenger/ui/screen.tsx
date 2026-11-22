"use client";

import { useEffect, useState } from "react";

import { cn } from "cn";

import { ChatList } from "@/features/messenger/ui/chat-list";
import { useSearchParams } from "@/lib/navigation";

import { useStoreMessengerStore } from "../model/store";
import { StoreChatPane } from "./chat-pane";

/** The shop's messenger: conversations with suppliers and platform support. */
export function StoreMessengerScreen() {
  const chats = useStoreMessengerStore((state) => state.chats);
  const activeId = useStoreMessengerStore((state) => state.activeId);
  const select = useStoreMessengerStore((state) => state.select);
  const togglePin = useStoreMessengerStore((state) => state.togglePin);
  const toggleBlock = useStoreMessengerStore((state) => state.toggleBlock);
  const removeChat = useStoreMessengerStore((state) => state.removeChat);
  const params = useSearchParams();
  const requested = params.get("chat");
  const [query, setQuery] = useState("");
  const [mobileOpen, setMobileOpen] = useState(() => Boolean(requested && chats.some((chat) => chat.id === requested)));
  const active = chats.find((chat) => chat.id === activeId) ?? chats[0];

  useEffect(() => {
    if (!requested) return;
    const exists = useStoreMessengerStore.getState().chats.some((chat) => chat.id === requested);
    if (exists) select(requested);
  }, [requested, select]);

  if (!active) {
    return (
      <div
        data-content-padding="false"
        className="flex h-[calc(100dvh-3rem)] items-center justify-center p-8 text-center text-muted-foreground text-sm"
      >
        Нет чатов, чтобы начать переписку
      </div>
    );
  }

  return (
    <div data-content-padding="false" className="flex h-[calc(100dvh-3rem)] w-full flex-col">
      <h1 className="sr-only">Сообщения</h1>
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <aside
          className={cn(
            "w-full shrink-0 flex-col bg-background lg:flex lg:w-80 lg:border-e",
            mobileOpen ? "hidden" : "flex",
          )}
        >
          <ChatList
            chats={chats}
            activeId={activeId}
            query={query}
            onQueryChange={setQuery}
            onSelect={(id) => {
              select(id);
              setMobileOpen(true);
            }}
            onPin={togglePin}
            onBlock={toggleBlock}
            onDelete={removeChat}
          />
        </aside>

        <section className={cn("min-w-0 flex-1 flex-col", mobileOpen ? "flex" : "hidden lg:flex")}>
          <StoreChatPane key={active.id} chat={active} chats={chats} onBack={() => setMobileOpen(false)} />
        </section>
      </div>
    </div>
  );
}
