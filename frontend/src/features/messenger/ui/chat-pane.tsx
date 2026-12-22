import { type ReactNode, useEffect, useState } from "react";

import { Lock } from "lucide-react";

import { Button } from "@/components/ui/button";

import type { Chat, OpenedItem } from "../domain/types";
import { canForward } from "../model/forward";
import { useMessengerStore } from "../model/store";
import { ChatHeader } from "./chat-header";
import { Composer } from "./composer";
import { DeleteMessagesDialog } from "./delete-messages-dialog";
import { DropZone } from "./drop-zone";
import { ForwardDialog } from "./forward-dialog";
import { MessageList } from "./message-list";
import { OpenedViewer } from "./opened-viewer";
import { PinnedBar } from "./pinned-bar";
import { SelectionBar } from "./selection-bar";
import { usePane } from "./use-pane";
import { usePendingFiles } from "./use-pending-files";

function BlockedBar({ onUnblock }: { onUnblock: () => void }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t bg-background px-4 py-3">
      <p className="flex items-center gap-2 text-muted-foreground text-sm">
        <Lock className="size-4" aria-hidden="true" />
        Чат заблокирован
      </p>
      <Button type="button" variant="outline" size="sm" onClick={onUnblock}>
        Разблокировать
      </Button>
    </div>
  );
}

/** One open conversation: header, pinned messages, messages, composer and all message dialogs. */
export function ChatPane({ chat, onBack }: { chat: Chat; onBack: () => void }) {
  const send = useMessengerStore((state) => state.send);
  const pinMessage = useMessengerStore((state) => state.pinMessage);
  const loadPinned = useMessengerStore((state) => state.loadPinned);
  const editMessage = useMessengerStore((state) => state.editMessage);
  const toggleBlock = useMessengerStore((state) => state.toggleBlock);
  const [opened, setOpened] = useState<OpenedItem | null>(null);
  const pane = usePane(chat);
  const files = usePendingFiles();
  const { mode, selectedIds } = pane;

  const pinnedKey = chat.pinnedMessageIds.join("|");
  useEffect(() => {
    if (pinnedKey) loadPinned(chat.id);
  }, [chat.id, pinnedKey, loadPinned]);

  let bottom: ReactNode;
  if (selectedIds) {
    const selected = chat.messages.filter((message) => selectedIds.has(message.id));
    bottom = (
      <SelectionBar
        count={selected.length}
        onCancel={pane.clearSelection}
        onForward={selected.some(canForward) ? () => pane.setForwarding(selected) : null}
        onDelete={selected.length > 0 ? () => pane.askDelete(selected) : null}
      />
    );
  } else if (chat.blocked) bottom = <BlockedBar onUnblock={() => toggleBlock(chat.id)} />;
  else {
    const editing = mode.kind === "edit" ? mode.message : null;
    bottom = (
      <Composer
        // Изменение — отдельное поле: недописанное сообщение возвращается, когда оно закончено.
        key={editing?.id ?? "write"}
        chat={chat}
        editing={editing}
        replyTo={mode.kind === "reply" ? mode.message : null}
        files={files}
        onCancel={pane.write}
        onSend={(content) => {
          send(chat.id, content, mode.kind === "reply" ? { replyTo: mode.message.id } : undefined);
          pane.write();
        }}
        onSaveEdit={(text) => {
          if (editing) editMessage(chat.id, editing.id, text);
          pane.write();
        }}
        onEditLast={pane.editLast}
      />
    );
  }

  return (
    <DropZone enabled={!chat.blocked && selectedIds === null && mode.kind !== "edit"} onFiles={files.add}>
      <ChatHeader chat={chat} onBack={onBack} />
      {chat.pinnedMessages.length > 0 ? (
        <PinnedBar
          messages={chat.pinnedMessages}
          onJump={(message) => void pane.jump(message.id)}
          onUnpin={(messageId) => pinMessage(chat.id, messageId)}
        />
      ) : null}
      <MessageList
        handle={pane.list}
        chat={chat}
        actions={pane.actions}
        highlightedId={pane.highlightedId}
        selectedIds={selectedIds}
        onOpen={setOpened}
      />
      {bottom}
      <OpenedViewer item={opened} onClose={() => setOpened(null)} />
      {pane.deleting ? (
        <DeleteMessagesDialog
          messages={pane.deleting}
          peerName={chat.name}
          onCancel={() => pane.askDelete(null)}
          onConfirm={pane.confirmDelete}
        />
      ) : null}
      <ForwardDialog
        messages={pane.forwarding}
        exceptChatId={chat.id}
        onClose={() => pane.setForwarding(null)}
        onForward={pane.forwardTo}
      />
    </DropZone>
  );
}
