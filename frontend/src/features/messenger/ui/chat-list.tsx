import { type ReactNode, useDeferredValue, useState } from "react";

import { Loader2, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

import type { Chat } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { visibleChats } from "./chat-order";
import { ChatRow } from "./chat-row";
import { DeleteChatDialog } from "./delete-chat-dialog";

const PLACES = ["a", "b", "c", "d", "e", "f"];

function ListSkeleton() {
  return (
    <div role="status" aria-label="Загружаем чаты…">
      {PLACES.map((place) => (
        <div key={place} className="flex items-center gap-3 px-2.5 py-2.5">
          <Skeleton className="size-11 shrink-0 rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-3.5 w-2/5" />
            <Skeleton className="h-3 w-4/5" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** Связь пропала: список и переписка на месте, но новое придёт, когда она вернётся. */
function ConnectionBanner() {
  const lost = useMessengerStore((state) => state.status === "ready" && !state.connected);
  return (
    <div role="status">
      {lost ? (
        <p className="flex items-center gap-2 border-b bg-muted/60 px-4 py-2 text-muted-foreground text-xs">
          <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
          Соединение…
        </p>
      ) : null}
    </div>
  );
}

const Note = ({ children }: { children: ReactNode }) => (
  <div className="flex flex-col items-center gap-3 px-3 py-8 text-center text-muted-foreground text-sm">{children}</div>
);

/** Conversations sorted by pin and the latest message, with search, counters and a right-click menu. */
export function ChatList({
  activeId,
  onSelect,
  onDeleted,
}: {
  activeId: string;
  onSelect: (id: string) => void;
  onDeleted: (id: string) => void;
}) {
  const chats = useMessengerStore((state) => state.chats);
  const status = useMessengerStore((state) => state.status);
  const more = useMessengerStore((state) => state.nextCursor !== null);
  const init = useMessengerStore((state) => state.init);
  const loadMoreChats = useMessengerStore((state) => state.loadMoreChats);
  const removeChat = useMessengerStore((state) => state.removeChat);
  const [query, setQuery] = useState("");
  const [deleting, setDeleting] = useState<Chat | null>(null);
  const visible = visibleChats(chats, useDeferredValue(query));

  let content: ReactNode;
  if (status === "error")
    content = (
      <Note>
        <p>Чаты не загрузились</p>
        <Button type="button" variant="outline" onClick={init}>
          Повторить
        </Button>
      </Note>
    );
  else if (status !== "ready") content = <ListSkeleton />;
  else if (visible.length === 0)
    content = <Note>{query.trim() ? "Ничего не нашлось" : "Здесь появятся ваши переписки"}</Note>;
  else
    content = (
      <ul className="flex flex-col gap-0.5">
        {visible.map((chat) => (
          <li key={chat.id}>
            <ChatRow chat={chat} active={chat.id === activeId} onSelect={onSelect} onDelete={setDeleting} />
          </li>
        ))}
      </ul>
    );

  return (
    <>
      <div className="flex h-16 shrink-0 items-center border-b px-3">
        <div className="relative w-full">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            name="chat-search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Поиск…"
            aria-label="Поиск по чатам"
            autoComplete="off"
            className="h-10 rounded-full border-transparent bg-muted ps-8 focus-visible:bg-background"
          />
        </div>
      </div>
      <ConnectionBanner />
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
        {content}
        {status === "ready" && more ? (
          <Button type="button" variant="ghost" className="mt-1 w-full" onClick={loadMoreChats}>
            Показать ещё
          </Button>
        ) : null}
      </div>
      <DeleteChatDialog
        chat={deleting}
        onCancel={() => setDeleting(null)}
        onConfirm={(chat) => {
          setDeleting(null);
          onDeleted(chat.id);
          removeChat(chat.id);
        }}
      />
    </>
  );
}
