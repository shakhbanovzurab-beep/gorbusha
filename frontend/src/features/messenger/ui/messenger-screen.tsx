"use client";

import { useEffect, useState } from "react";

import { cn } from "cn";

import { useSearchParams } from "@/lib/navigation";

import { useMessengerStore } from "../model/store";
import { ChatList } from "./chat-list";
import { ChatPane } from "./chat-pane";

/** The messenger surface: the conversation list and the open chat, edge to edge. */
export function MessengerScreen() {
  const chats = useMessengerStore((state) => state.chats);
  const activeId = useMessengerStore((state) => state.activeId);
  const status = useMessengerStore((state) => state.status);
  const init = useMessengerStore((state) => state.init);
  const ensureConversation = useMessengerStore((state) => state.ensureConversation);
  const select = useMessengerStore((state) => state.select);
  const togglePin = useMessengerStore((state) => state.togglePin);
  const toggleBlock = useMessengerStore((state) => state.toggleBlock);
  const removeChat = useMessengerStore((state) => state.removeChat);
  const leave = useMessengerStore((state) => state.leave);
  const seen = useMessengerStore((state) => state.seen);
  const requested = useSearchParams().get("chat");
  const [query, setQuery] = useState("");
  const [mobileOpen, setMobileOpen] = useState(Boolean(requested));
  const active = chats.find((chat) => chat.id === activeId) ?? chats[0];

  useEffect(() => {
    init();
  }, [init]);

  // Вернулся во вкладку — открытый чат дочитан, и собеседник видит вторую галочку.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") seen();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [seen]);

  useEffect(() => {
    if (status === "ready" && requested) ensureConversation(requested);
  }, [ensureConversation, requested, status]);

  if (!active) {
    return (
      <div
        data-content-padding="false"
        className="flex h-[calc(100dvh-3rem)] items-center justify-center p-8 text-center text-muted-foreground text-sm"
      >
        {status === "loading" ? "Загружаем сообщения…" : "Нет чатов, чтобы начать переписку"}
      </div>
    );
  }

  return (
    <>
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
            <ChatPane
              key={active.id}
              chat={active}
              chats={chats}
              onBack={() => {
                setMobileOpen(false);
                leave();
              }}
            />
          </section>
        </div>
      </div>
    </>
  );
}
