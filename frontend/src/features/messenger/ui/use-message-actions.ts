import { toast } from "sonner";

import type { Message } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { canEditMessage, type MessageActions } from "./message-actions";

/** What the pane changes when a message action opens a reply, an edit, a selection or a forward. */
export interface PaneControls {
  setReply: (message: Message | null) => void;
  setEditing: (message: Message | null) => void;
  setSelectedIds: (ids: Set<string> | null) => void;
  setForwarding: (message: Message) => void;
}

/** The actions of one chat's messages: the context menu, reactions and failed sends. */
export function useMessageActions(chatId: string, pane: PaneControls): MessageActions {
  const react = useMessengerStore((state) => state.react);
  const pinMessage = useMessengerStore((state) => state.pinMessage);
  const deleteMessages = useMessengerStore((state) => state.deleteMessages);
  const retry = useMessengerStore((state) => state.retry);
  const discard = useMessengerStore((state) => state.discard);
  const { setReply, setEditing, setSelectedIds, setForwarding } = pane;

  return {
    reply: (message) => {
      setReply(message);
      setEditing(null);
      setSelectedIds(null);
    },
    pin: (message) => pinMessage(chatId, message.id),
    copy: (message) => {
      if (message.kind !== "text") return;
      if (!navigator.clipboard) {
        toast.error("Буфер обмена недоступен");
        return;
      }
      navigator.clipboard
        .writeText(message.text)
        .then(() => toast.success("Текст скопирован"))
        .catch(() => toast.error("Не удалось скопировать текст"));
    },
    forward: (message) => setForwarding(message),
    edit: (message) => {
      if (canEditMessage(message)) {
        setEditing(message);
        setReply(null);
        setSelectedIds(null);
      } else {
        toast.error("Изменить можно только сообщение не старше часа");
      }
    },
    remove: (message) => {
      deleteMessages(chatId, [message.id]);
      toast.success("Сообщение удалено");
    },
    select: (message) => {
      setSelectedIds(new Set([message.id]));
      setReply(null);
      setEditing(null);
    },
    react: (message, emoji) => react(chatId, message.id, emoji),
    retry: (message) => retry(chatId, message.clientId ?? message.id),
    discard: (message) => discard(chatId, message.clientId ?? message.id),
  };
}
