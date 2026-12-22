import { useState } from "react";

import { cn } from "cn";
import { ChevronDown, CircleCheck, Copy, Forward, Pencil, Pin, Reply, Trash2 } from "lucide-react";

import { ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator } from "@/components/ui/context-menu-items";

import type { Message } from "../domain/types";
import { canForward } from "../model/forward";
import { EMOJI_GROUPS } from "./emoji-data";
import { canDeleteMessage, canEditMessage, type MessageActions } from "./message-actions";

const QUICK = ["❤️", "🤝", "🔥", "😂", "👍", "👎", "😍"];

/** Telegram's message menu: reactions on top, then reply, pin, copy, forward, edit, delete and select. */
export function MessageContextMenu({
  message,
  pinned,
  actions,
}: {
  message: Message;
  pinned: boolean;
  actions: MessageActions;
}) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const [groupKey, setGroupKey] = useState(EMOJI_GROUPS[0].key);
  const group = EMOJI_GROUPS.find((item) => item.key === groupKey) ?? EMOJI_GROUPS[0];

  return (
    <ContextMenuContent className="w-72 p-1.5">
      <div className="flex items-center justify-between border-b p-1 pb-1.5">
        {QUICK.map((emoji) => (
          // Пункт меню, а не кнопка: меню закрывается само, а до реакций можно дойти стрелками.
          <ContextMenuItem
            key={emoji}
            onSelect={() => actions.react(message, emoji)}
            aria-label={`Реакция ${emoji}`}
            className={cn("size-8 justify-center rounded-full p-0 text-lg", message.myReaction === emoji && "bg-muted")}
          >
            {emoji}
          </ContextMenuItem>
        ))}
        <button
          type="button"
          onClick={() => setPickerOpen((value) => !value)}
          aria-label={pickerOpen ? "Скрыть все реакции" : "Все реакции"}
          aria-expanded={pickerOpen}
          className="flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <ChevronDown className={cn("size-3.5 transition-transform", pickerOpen && "rotate-180")} />
        </button>
      </div>

      {pickerOpen ? (
        <div className="border-b p-1 pb-2">
          <div className="mb-1 flex gap-0.5 overflow-x-auto">
            {EMOJI_GROUPS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setGroupKey(item.key)}
                aria-label={item.label}
                aria-pressed={item.key === groupKey}
                className={cn(
                  "flex size-7 shrink-0 items-center justify-center rounded-md text-base",
                  item.key === groupKey ? "bg-muted" : "opacity-60 hover:bg-muted hover:opacity-100",
                )}
              >
                {item.icon}
              </button>
            ))}
          </div>
          <div className="grid max-h-36 grid-cols-8 overflow-y-auto">
            {group.emojis.map((emoji, index) => (
              <ContextMenuItem
                key={`${group.key}-${emoji}-${index}`}
                onSelect={() => actions.react(message, emoji)}
                aria-label={`Реакция ${emoji}`}
                className="size-7 justify-center p-0 text-base"
              >
                {emoji}
              </ContextMenuItem>
            ))}
          </div>
        </div>
      ) : null}

      <ContextMenuItem onSelect={() => actions.reply(message)}>
        <Reply />
        Ответить
      </ContextMenuItem>
      <ContextMenuItem onSelect={() => actions.pin(message)}>
        <Pin />
        {pinned ? "Открепить" : "Закрепить"}
      </ContextMenuItem>
      {message.kind === "text" ? (
        <ContextMenuItem onSelect={() => actions.copy(message)}>
          <Copy />
          Копировать текст
        </ContextMenuItem>
      ) : null}
      {canForward(message) ? (
        <ContextMenuItem onSelect={() => actions.forward(message)}>
          <Forward />
          Переслать
        </ContextMenuItem>
      ) : null}
      {canEditMessage(message) ? (
        <ContextMenuItem onSelect={() => actions.edit(message)}>
          <Pencil />
          Изменить
        </ContextMenuItem>
      ) : null}
      <ContextMenuItem onSelect={() => actions.select(message)}>
        <CircleCheck />
        Выбрать
      </ContextMenuItem>
      {canDeleteMessage(message) ? (
        <>
          <ContextMenuSeparator />
          <ContextMenuItem variant="destructive" onSelect={() => actions.remove(message)}>
            <Trash2 />
            Удалить у обоих…
          </ContextMenuItem>
        </>
      ) : null}
    </ContextMenuContent>
  );
}
