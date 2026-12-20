import { useState } from "react";

import { Smile } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { EMOJI_GROUPS } from "./emoji-data";

const STORAGE_KEY = "gorbusha.messenger.recent-emoji";

const readRecent = (): string[] => {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const value: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string").slice(0, 16) : [];
  } catch {
    return [];
  }
};

/** The emoji library: categories, recent emoji and a grid that inserts into the message. */
export function EmojiPicker({ onPick }: { onPick: (emoji: string) => void }) {
  const [key, setKey] = useState(EMOJI_GROUPS[0].key);
  const [recent, setRecent] = useState<string[]>(readRecent);
  const active = EMOJI_GROUPS.find((group) => group.key === key) ?? EMOJI_GROUPS[0];

  const pick = (emoji: string) => {
    onPick(emoji);
    const next = [emoji, ...recent.filter((item) => item !== emoji)].slice(0, 16);
    setRecent(next);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // A full or blocked storage only loses the recent row.
    }
  };

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" aria-label="Эмодзи" title="Эмодзи">
          <Smile className="size-5" />
        </Button>
      </PopoverTrigger>
      <PopoverContent side="top" align="end" className="w-[min(22rem,calc(100vw-1rem))] overflow-hidden p-0">
        <div className="flex flex-wrap items-center gap-0.5 border-b p-1.5">
          {EMOJI_GROUPS.map((group) => (
            <button
              key={group.key}
              type="button"
              onClick={() => setKey(group.key)}
              title={group.label}
              aria-label={group.label}
              aria-pressed={group.key === key}
              className={
                group.key === key
                  ? "flex size-8 shrink-0 items-center justify-center rounded-md bg-muted text-lg"
                  : "flex size-8 shrink-0 items-center justify-center rounded-md text-lg opacity-60 hover:bg-muted hover:opacity-100"
              }
            >
              {group.icon}
            </button>
          ))}
        </div>

        <div className="max-h-72 overflow-y-auto p-2">
          {recent.length > 0 ? (
            <>
              <p className="px-1 pb-1 text-muted-foreground text-xs">Часто используемые</p>
              <div className="grid grid-cols-8">
                {recent.map((emoji) => (
                  <EmojiButton key={`recent-${emoji}`} emoji={emoji} onPick={pick} />
                ))}
              </div>
            </>
          ) : null}
          <p className="px-1 pt-2 pb-1 text-muted-foreground text-xs">{active.label}</p>
          <div className="grid grid-cols-8">
            {active.emojis.map((emoji) => (
              <EmojiButton key={`${active.key}-${emoji}`} emoji={emoji} onPick={pick} />
            ))}
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}

function EmojiButton({ emoji, onPick }: { emoji: string; onPick: (emoji: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onPick(emoji)}
      className="flex size-9 items-center justify-center rounded-md text-xl transition-colors hover:bg-muted"
    >
      {emoji}
    </button>
  );
}
