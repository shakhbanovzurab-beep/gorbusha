"use client";

import { useState } from "react";

import { Lock } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { Chat, MediaItem, Message, MessageContent } from "@/features/messenger/domain/types";
import { ChatHeader } from "@/features/messenger/ui/chat-header";
import { Composer } from "@/features/messenger/ui/composer";
import { EditMessageDialog } from "@/features/messenger/ui/edit-message-dialog";
import { ForwardDialog } from "@/features/messenger/ui/forward-dialog";
import { MediaViewer } from "@/features/messenger/ui/media-viewer";
import { canEditMessage, type MessageActions } from "@/features/messenger/ui/message-actions";
import { MessageList } from "@/features/messenger/ui/message-list";
import { PinnedBar } from "@/features/messenger/ui/pinned-bar";
import { SelectionBar } from "@/features/messenger/ui/selection-bar";

import { useStoreMessengerStore } from "../model/store";

/** One shop–supplier conversation with the messenger's message actions. */
export function StoreChatPane({ chat, chats, onBack }: { chat: Chat; chats: Chat[]; onBack: () => void }) {
  const send = useStoreMessengerStore((state) => state.send);
  const react = useStoreMessengerStore((state) => state.react);
  const pinMessage = useStoreMessengerStore((state) => state.pinMessage);
  const editMessage = useStoreMessengerStore((state) => state.editMessage);
  const deleteMessages = useStoreMessengerStore((state) => state.deleteMessages);
  const forwardMessages = useStoreMessengerStore((state) => state.forwardMessages);
  const toggleBlock = useStoreMessengerStore((state) => state.toggleBlock);

  const [media, setMedia] = useState<MediaItem | null>(null);
  const [reply, setReply] = useState<Message | null>(null);
  const [editing, setEditing] = useState<Message | null>(null);
  const [forwarding, setForwarding] = useState<Message[] | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string> | null>(null);

  const sendMessage = (content: MessageContent) => {
    send(chat.id, content, reply ? { replyTo: reply.id } : undefined);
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

  const pinnedMessage = chat.pinnedMessageId
    ? chat.messages.find((message) => message.id === chat.pinnedMessageId)
    : undefined;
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
      {pinnedMessage ? (
        <PinnedBar message={pinnedMessage} onUnpin={() => pinMessage(chat.id, pinnedMessage.id)} />
      ) : null}
      <MessageList
        chat={chat}
        actions={actions}
        pinnedId={chat.pinnedMessageId}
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
      ) : null}
      {!selectedIds && chat.blocked ? (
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
      ) : null}
      {!selectedIds && !chat.blocked ? (
        <Composer key={chat.id} chat={chat} replyTo={reply} onCancelReply={() => setReply(null)} onSend={sendMessage} />
      ) : null}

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
