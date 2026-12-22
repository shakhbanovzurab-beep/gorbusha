import { Mic, MicOff, PhoneOff } from "lucide-react";

import { hangUp, toggleMute } from "../model/call";
import { useCallStore } from "../model/call-state";
import { PeerVideo } from "./call-media";
import { CallStatusLine } from "./call-status";

const ROUND =
  "flex size-10 shrink-0 items-center justify-center rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white";

/** Свёрнутый звонок: разговор идёт, а кабинетом можно пользоваться. */
export function CallPill({ onExpand }: { onExpand: () => void }) {
  const peerName = useCallStore((state) => state.peerName);
  const muted = useCallStore((state) => state.muted);
  const peerVisible = useCallStore((state) => state.status === "active" && state.peerCameraOn);

  return (
    <section
      aria-label={`Звонок: ${peerName}`}
      className="fixed end-3 top-[calc(3.5rem+var(--safe-top))] z-[80] w-64 overflow-hidden rounded-2xl bg-zinc-900 text-white shadow-2xl ring-1 ring-white/10"
    >
      {peerVisible ? (
        <button type="button" onClick={onExpand} aria-label="Развернуть звонок" className="block w-full">
          <PeerVideo className="aspect-video w-full bg-black object-cover" />
        </button>
      ) : null}
      <div className="flex items-center gap-1 p-2">
        <button
          type="button"
          onClick={onExpand}
          aria-label={`Развернуть звонок: ${peerName}`}
          className="min-w-0 flex-1 rounded-lg px-2 py-1 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
        >
          <span className="block truncate font-medium text-sm">{peerName}</span>
          <span className="block truncate text-white/70 text-xs">
            <CallStatusLine />
          </span>
        </button>
        <button
          type="button"
          onClick={toggleMute}
          aria-pressed={muted}
          aria-label="Выключить микрофон"
          className={`${ROUND} bg-white/10 hover:bg-white/20`}
        >
          {muted ? <MicOff className="size-4" aria-hidden="true" /> : <Mic className="size-4" aria-hidden="true" />}
        </button>
        <button
          type="button"
          onClick={hangUp}
          aria-label="Завершить звонок"
          className={`${ROUND} bg-red-600 hover:bg-red-700`}
        >
          <PhoneOff className="size-4" aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}
