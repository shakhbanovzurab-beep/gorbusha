import { type ReactNode, useEffect, useRef } from "react";

import { cn } from "cn";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";

import { useMessengerStore } from "../model/store";
import { ChatList } from "./chat-list";
import { ChatPane } from "./chat-pane";
import { useChatRoute } from "./use-chat-route";
import { useKeyboardInset } from "./use-keyboard-inset";

const Placeholder = ({ children }: { children: ReactNode }) => (
  <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center text-muted-foreground text-sm">
    {children}
  </div>
);

/** The messenger surface: the conversation list and the open chat, edge to edge. */
export function MessengerScreen() {
  const init = useMessengerStore((state) => state.init);
  const seen = useMessengerStore((state) => state.seen);
  const { requested, missing, select, close } = useChatRoute();
  const active = useMessengerStore((state) =>
    requested ? state.chats.find((chat) => chat.id === requested || chat.accountId === requested) : undefined,
  );
  const failed = useMessengerStore((state) => state.status === "error");
  const root = useRef<HTMLDivElement>(null);
  useKeyboardInset(root);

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

  let pane: ReactNode;
  if (active) pane = <ChatPane key={active.id} chat={active} onBack={close} />;
  else if (requested === null) pane = <Placeholder>Выберите чат, чтобы открыть переписку</Placeholder>;
  else if (missing || failed)
    pane = (
      <Placeholder>
        <p>{missing ? "Такого чата нет" : "Чат не загрузился"}</p>
        <Button type="button" variant="outline" onClick={close}>
          К списку чатов
        </Button>
      </Placeholder>
    );
  else
    pane = (
      <Placeholder>
        <Loader2 className="size-6 animate-spin" role="img" aria-label="Открываем чат…" />
      </Placeholder>
    );

  return (
    <div
      ref={root}
      data-content-padding="false"
      data-panel-immersive={requested === null ? undefined : ""}
      className="flex h-(--panel-screen) w-full touch-manipulation overflow-hidden"
    >
      <h1 className="sr-only">Сообщения</h1>
      <aside
        aria-label="Чаты"
        className={cn(
          "w-full shrink-0 flex-col bg-background lg:flex lg:w-80 lg:border-e xl:w-96",
          requested === null ? "flex" : "hidden",
        )}
      >
        <ChatList
          activeId={active?.id ?? ""}
          onSelect={select}
          onDeleted={(id) => (id === active?.id ? close() : undefined)}
        />
      </aside>
      <section
        aria-label="Переписка"
        className={cn("min-w-0 flex-1 flex-col lg:flex", requested === null ? "hidden" : "flex")}
      >
        {pane}
      </section>
    </div>
  );
}
