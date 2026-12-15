"use client";

import { useMailFilters, useMailPlace } from "../../model/mail-route";
import { useMessages } from "../../model/queries";
import { DraftsList } from "../drafts/drafts-list";
import { WaitingList } from "../waiting/waiting-list";
import { ListToolbar } from "./list-toolbar";
import { MessageList } from "./message-list";
import { SearchBar } from "./search-bar";

/** Средняя колонка: поиск, действия и письма выбранного места — или «Ждут вас», или черновики. */
export function ListPane() {
  const place = useMailPlace();
  const filters = useMailFilters();
  const messages = useMessages(place, filters);
  const items = messages.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-col gap-2 border-b px-3 py-2">
        <SearchBar />
        {place.kind === "waiting" || place.kind === "drafts" ? null : <ListToolbar items={items} />}
      </div>
      <div className="min-h-0 flex-1">
        {place.kind === "waiting" ? <WaitingList /> : null}
        {place.kind === "drafts" ? <DraftsList /> : null}
        {place.kind === "waiting" || place.kind === "drafts" ? null : <MessageList query={messages} items={items} />}
      </div>
    </div>
  );
}
