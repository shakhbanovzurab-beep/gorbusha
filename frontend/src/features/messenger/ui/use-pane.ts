import { useRef, useState } from "react";

import { toast } from "sonner";

import type { Chat, Message } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { canEditMessage } from "./message-actions";
import type { MessageListHandle } from "./message-list";
import { useMessageActions } from "./use-message-actions";

const HIGHLIGHT_MS = 1_800;

type TextMessage = Extract<Message, { kind: "text" }>;

/** Что человек сейчас делает в поле ввода: отвечает, меняет своё или просто пишет. */
type Mode = { kind: "write" } | { kind: "reply"; message: Message } | { kind: "edit"; message: TextMessage };

/** Состояние открытой беседы: ответ, изменение, выбор сообщений и диалоги над ними. */
export function usePane(chat: Chat) {
  const reach = useMessengerStore((state) => state.reach);
  const deleteMessages = useMessengerStore((state) => state.deleteMessages);
  const forwardMessages = useMessengerStore((state) => state.forwardMessages);
  // Только id: зависимость от всей беседы делала бы действия новыми на каждое сообщение и перерисовывала все строки.
  const chatId = chat.id;
  const list = useRef<MessageListHandle>(null);
  const highlight = useRef<number | null>(null);
  const [mode, setMode] = useState<Mode>({ kind: "write" });
  const [selectedIds, setSelectedIds] = useState<Set<string> | null>(null);
  const [forwarding, setForwarding] = useState<Message[] | null>(null);
  const [deleting, setDeleting] = useState<Message[] | null>(null);
  const [highlightedId, setHighlightedId] = useState<string | null>(null);

  const jump = async (messageId: string) => {
    const found = await reach(chatId, messageId).catch(() => null);
    if (found === null) toast.error("Сообщение не загрузилось", { description: "Проверьте соединение" });
    else if (!found) toast.info("Этого сообщения уже нет");
    if (!found) return;
    // Подгруженная история появится на экране в следующем кадре.
    requestAnimationFrame(() => {
      list.current?.scrollTo(messageId);
      setHighlightedId(messageId);
      if (highlight.current !== null) window.clearTimeout(highlight.current);
      highlight.current = window.setTimeout(() => setHighlightedId(null), HIGHLIGHT_MS);
    });
  };

  const actions = useMessageActions(chat, {
    reply: (message) => setMode({ kind: "reply", message }),
    edit: (message) => setMode({ kind: "edit", message }),
    jump: (messageId) => void jump(messageId),
    forward: setForwarding,
    confirmDelete: setDeleting,
    toggleSelected: (id) =>
      setSelectedIds((now) => {
        const next = new Set(now);
        if (!next.delete(id)) next.add(id);
        return next.size > 0 ? next : null;
      }),
  });

  return {
    list,
    actions,
    jump,
    mode,
    write: () => setMode({ kind: "write" }),
    editLast: () => {
      const last = chat.messages.findLast((message) => canEditMessage(message));
      if (last?.kind === "text") setMode({ kind: "edit", message: last });
    },
    highlightedId,
    selectedIds,
    clearSelection: () => setSelectedIds(null),
    deleting,
    askDelete: setDeleting,
    confirmDelete: (forEveryone: boolean) => {
      deleteMessages(chatId, deleting?.map((message) => message.id) ?? [], forEveryone);
      setDeleting(null);
      setSelectedIds(null);
    },
    forwarding,
    setForwarding,
    forwardTo: (target: Chat) => {
      const ids = forwarding?.map((message) => message.id) ?? [];
      const sent = forwardMessages(chatId, ids, target.id);
      if (sent === 0) toast.error("Эти сообщения нельзя переслать");
      else toast.success(`Переслано в «${target.name}»${sent < ids.length ? `: ${sent} из ${ids.length}` : ""}`);
      setForwarding(null);
      setSelectedIds(null);
    },
  };
}
