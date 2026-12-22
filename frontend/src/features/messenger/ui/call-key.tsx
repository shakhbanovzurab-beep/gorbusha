import { useId, useState } from "react";

import { Lock } from "lucide-react";

import { useCallStore } from "../model/call-state";

const EXPLAINED = {
  ready:
    "Голос и видео зашифрованы сквозным шифрованием: они идут между вашими устройствами, сервер их не слышит. Назовите эмодзи друг другу — если они совпали, никто не вмешался в соединение.",
  unknown:
    "Голос и видео зашифрованы, но у собеседника открыта прежняя версия Gorbusha, и сверить ключ нельзя. Попросите обновить страницу.",
} as const;

/** The call's emoji key under the name; a tap explains how to check it with the other person. */
export function CallKey() {
  const key = useCallStore((state) => state.key);
  const [open, setOpen] = useState(false);
  const explanation = useId();
  if (key.state === "checking") return null;

  return (
    <div className="mt-2 flex flex-col items-center gap-2">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={explanation}
        aria-label={key.state === "ready" ? `Ключ шифрования звонка: ${key.emoji.join(" ")}` : undefined}
        className="flex min-h-10 items-center gap-2 rounded-full bg-white/10 px-4 text-white/80 text-xs transition-colors hover:bg-white/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <Lock className="size-3.5" aria-hidden="true" />
        {key.state === "ready" ? (
          <span className="text-xl tracking-[0.15em]" aria-hidden="true">
            {key.emoji.join("")}
          </span>
        ) : (
          "Ключ не проверен"
        )}
      </button>
      <p id={explanation} hidden={!open} className="max-w-80 text-pretty text-white/80 text-xs">
        {EXPLAINED[key.state]}
      </p>
    </div>
  );
}
