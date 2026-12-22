import { toast } from "sonner";

import type { Chat, Message } from "../domain/types";
import { startCall } from "../model/call";
import { useMessengerStore } from "../model/store";
import { canEditMessage, type MessageActions } from "./message-actions";

type TextMessage = Extract<Message, { kind: "text" }>;

/** What the pane changes when a message action opens a reply, an edit, a selection or a dialog. */
export interface PaneControls {
  reply: (message: Message) => void;
  edit: (message: TextMessage) => void;
  toggleSelected: (id: string) => void;
  jump: (messageId: string) => void;
  forward: (messages: Message[]) => void;
  confirmDelete: (messages: Message[]) => void;
}

function copyText(message: Message): void {
  if (message.kind !== "text") return;
  navigator.clipboard.writeText(message.text).then(
    () => toast.success("Текст скопирован"),
    () => toast.error("Текст не скопирован", { description: "Разрешите доступ к буферу обмена" }),
  );
}

/** The actions of one chat's messages: the context menu, reactions, swipes and failed sends. */
export function useMessageActions({ id, name }: Pick<Chat, "id" | "name">, pane: PaneControls): MessageActions {
  const react = useMessengerStore((state) => state.react);
  const pinMessage = useMessengerStore((state) => state.pinMessage);
  const retry = useMessengerStore((state) => state.retry);
  const discard = useMessengerStore((state) => state.discard);

  return {
    reply: pane.reply,
    jump: pane.jump,
    pin: (message) => pinMessage(id, message.id),
    copy: copyText,
    forward: (message) => pane.forward([message]),
    edit: (message) => {
      if (message.kind === "text" && canEditMessage(message)) pane.edit(message);
      else toast.error("Изменить можно только сообщение не старше часа");
    },
    remove: (message) => pane.confirmDelete([message]),
    select: (message) => pane.toggleSelected(message.id),
    react: (message, emoji) => react(id, message.id, emoji),
    callBack: (media) => void startCall({ id, name }, media),
    retry: (message) => retry(id, message.clientId ?? message.id),
    discard: (message) => discard(id, message.clientId ?? message.id),
  };
}
