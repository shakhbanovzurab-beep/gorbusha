"use client";

import { useEffect, useState } from "react";

import { Lock } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";

import type { Chat, MediaItem, Message, MessageContent } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { ChatHeader } from "./chat-header";
import { Composer } from "./composer";
import { EditMessageDialog } from "./edit-message-dialog";
import { ForwardDialog } from "./forward-dialog";
import { MediaViewer } from "./media-viewer";
import { canEditMessage, type MessageActions } from "./message-actions";
import { MessageList } from "./message-list";
import { PinnedBar } from "./pinned-bar";
import { SelectionBar } from "./selection-bar";

/** One open conversation: header, pinned message, messages, composer and all message dialogs. */
export function ChatPane({ chat, chats, onBack }: { chat: Chat; chats: Chat[]; onBack: () => void }) {
  const send = useMessengerStore((state) => state.send);
  const react = useMessengerStore((state) => state.react);
  const pinMessage = useMessengerStore((state) => state.pinMessage);
  const focusMessage = useMessengerStore((state) => state.focusMessage);
  const loadPinned = useMessengerStore((state) => state.loadPinned);
  const editMessage = useMessengerStore((state) => state.editMessage);
  const deleteMessages = useMessengerStore((state) => state.deleteMessages);
  const forwardMessages = useMessengerStore((state) => state.forwardMessages);
  const toggleBlock = useMessengerStore((state) => state.toggleBlock);

  const [media, setMedia] = useState<MediaItem | null>(null);
  const [reply, setReply] = useState<Message | null>(null);
  const [editing, setEditing] = useState<Message | null>(null);
  const [forwarding, setForwarding] = useState<Message[] | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string> | null>(null);
  const [focus, setFocus] = useState<{ chatId: string; id: string; nonce: number } | null>(null);

  const pinnedKey = chat.pinnedMessageIds.join("|");
  useEffect(() => {
    if (pinnedKey) loadPinned(chat.id);
  }, [chat.id, pinnedKey, loadPinned]);
  useEffect(() => setFocus(null), [chat.id]);
  const pinnedMessages = chat.pinnedMessages;
  const jumpTo = async (message: Message) => {
    setFocus({ chatId: chat.id, id: message.id, nonce: Date.now() });
    try {
      await focusMessage(chat.id, message);
    } catch {
      setFocus(null);
      toast.error("Не удалось открыть закреплённое сообщение");
    }
  };

  const sendMessage = (content: MessageContent, options?: { onFailed?: () => void }) => {
    send(chat.id, content, { ...(reply ? { replyTo: reply.id } : {}), ...options });
    setReply(null);
  };

  const toggleSelected = (id: string) =>
    setSelectedIds((current) => {
      if (!current) return current;
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const actions: MessageActions = {
    reply: (message) => {
      setReply(message);
      setEditing(null);
      setSelectedIds(null);
    },
    pin: (message) => pinMessage(chat.id, message.id),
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
    forward: (message) => setForwarding([message]),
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
      deleteMessages(chat.id, [message.id]);
      toast.success("Сообщение удалено");
    },
    select: (message) => {
      setSelectedIds(new Set([message.id]));
      setReply(null);
      setEditing(null);
    },
    react: (message, emoji) => react(chat.id, message.id, emoji),
  };

  const selectedMessages = selectedIds ? chat.messages.filter((message) => selectedIds.has(message.id)) : [];
  const forwardTargets = chats.filter((target) => target.id !== chat.id);

  const deleteSelected = () => {
    if (!selectedIds?.size) return;
    deleteMessages(chat.id, [...selectedIds]);
    setSelectedIds(null);
    toast.success("Сообщения удалены");
  };

  return (
    <>
      <ChatHeader chat={chat} onBack={onBack} />
      {pinnedMessages.length > 0 ? (
        <PinnedBar
          messages={pinnedMessages}
          onJump={(message) => void jumpTo(message)}
          onUnpin={(messageId) => pinMessage(chat.id, messageId)}
        />
      ) : null}
      <MessageList
        chat={chat}
        actions={actions}
        pinnedIds={chat.pinnedMessageIds}
        focusId={focus?.chatId === chat.id ? focus.id : null}
        focusNonce={focus?.nonce}
        onFocusDone={() => setFocus(null)}
        selectedIds={selectedIds}
        onToggleSelect={toggleSelected}
        onOpenMedia={setMedia}
      />

      {selectedIds ? (
        <SelectionBar
          count={selectedIds.size}
          onCancel={() => setSelectedIds(null)}
          onForward={() => {
            if (selectedMessages.length) setForwarding(selectedMessages);
          }}
          onDelete={deleteSelected}
        />
      ) : chat.blocked ? (
        <div className="border-t bg-background p-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border bg-muted/30 px-4 py-2.5">
            <p className="flex items-center gap-2 text-muted-foreground text-sm">
              <Lock className="size-4" aria-hidden="true" />
              Чат заблокирован
            </p>
            <Button type="button" variant="outline" size="sm" onClick={() => toggleBlock(chat.id)}>
              Разблокировать
            </Button>
          </div>
        </div>
      ) : (
        <Composer key={chat.id} chat={chat} replyTo={reply} onCancelReply={() => setReply(null)} onSend={sendMessage} />
      )}

      <MediaViewer media={media} onClose={() => setMedia(null)} />
      <EditMessageDialog
        message={editing}
        onOpenChange={(open) => (open ? undefined : setEditing(null))}
        onSave={(text) => {
          if (editing) {
            editMessage(chat.id, editing.id, text);
            toast.success("Сообщение изменено");
          }
          setEditing(null);
        }}
      />
      <ForwardDialog
        messages={forwarding}
        chats={forwardTargets}
        onClose={() => setForwarding(null)}
        onForward={(targetId) => {
          if (forwarding?.length) {
            forwardMessages(
              chat.id,
              forwarding.map((message) => message.id),
              targetId,
            );
            const target = chats.find((item) => item.id === targetId);
            toast.success(`Переслано в «${target?.name ?? "чат"}»`);
          }
          setForwarding(null);
          setSelectedIds(null);
        }}
      />
    </>
  );
}
