import { useState } from "react";

import { Lock } from "lucide-react";

import { useCallStore } from "../model/call";
import { useCallKey } from "../model/call-verification";

/** The call's emoji key under the name; a tap explains how to check it with the other person. */
export function CallKey() {
  const callId = useCallStore((state) => state.callId);
  const key = useCallKey((state) => (state.callId === callId ? state.emoji : null));
  const [open, setOpen] = useState(false);

  if (!key) {
    return (
      <span className="mt-1 inline-flex items-center gap-1 text-[10px] text-white/45 uppercase tracking-widest">
        <Lock className="size-3" aria-hidden="true" />
        Защищённое соединение
      </span>
    );
  }

  return (
    <div className="mt-2 flex flex-col items-center gap-2">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-label={`Ключ шифрования звонка: ${key.join(" ")}`}
        className="pointer-events-auto rounded-full bg-white/10 px-3 py-1 text-2xl tracking-[0.2em] transition-colors hover:bg-white/15"
      >
        {key.join("")}
      </button>
      {open ? (
        <p className="pointer-events-auto max-w-72 text-balance text-white/70 text-xs">
          Звонок зашифрован сквозным шифрованием: голос и видео идут между вашими устройствами, сервер их не видит. Если
          у собеседника те же эмодзи, никто не вмешался в соединение.
        </p>
      ) : null}
    </div>
  );
}
