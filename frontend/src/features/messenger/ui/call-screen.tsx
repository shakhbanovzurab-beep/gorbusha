import { useEffect, useRef } from "react";

import { ChevronDown, MicOff } from "lucide-react";

import { useCallStore } from "../model/call-state";
import { CallFooter } from "./call-footer";
import { CallKey } from "./call-key";
import { PeerVideo } from "./call-media";
import { CallStatusLine } from "./call-status";
import { ChatAvatar } from "./chat-avatar";
import { OwnVideoWindow } from "./own-video-window";

/** Полноэкранный звонок: собеседник, своя камера, ключ и кнопки. */
export function CallScreen({ onMinimize }: { onMinimize: () => void }) {
  const incoming = useCallStore((state) => state.status === "incoming");
  const active = useCallStore((state) => state.status === "active");
  const peerName = useCallStore((state) => state.peerName);
  const cameraOn = useCallStore((state) => state.cameraOn);
  const peerMuted = useCallStore((state) => state.peerMuted);
  const peerVisible = useCallStore((state) => state.status === "active" && state.peerCameraOn);
  const dialog = useRef<HTMLDialogElement>(null);

  // showModal отдаёт звонку фокус и клавиатуру и не пускает их на страницу под ним.
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-label={`Звонок: ${peerName}`}
      onCancel={(event) => {
        // Escape сворачивает разговор, но не обрывает его.
        event.preventDefault();
        if (!incoming) onMinimize();
      }}
      className="m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden overscroll-contain bg-zinc-950 text-white"
    >
      {peerVisible ? <PeerVideo className="absolute inset-0 size-full object-contain" /> : null}
      {cameraOn ? <OwnVideoWindow /> : null}
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/70 via-transparent to-black/80" />
      {/* Мимо кнопок нажатие проходит насквозь: своё видео можно взять и под этим слоем. */}
      <div className="pointer-events-none relative z-20 flex h-full flex-col [&_button]:pointer-events-auto">
        {incoming ? null : (
          <button
            type="button"
            onClick={onMinimize}
            aria-label="Свернуть звонок"
            className="absolute start-3 top-[calc(0.75rem+var(--safe-top))] flex size-11 items-center justify-center rounded-full bg-white/10 transition-colors hover:bg-white/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
          >
            <ChevronDown className="size-5" aria-hidden="true" />
          </button>
        )}
        <header className="flex flex-col items-center gap-1 px-16 pt-[calc(2rem+var(--safe-top))] text-center">
          <h2 className="line-clamp-2 max-w-full break-words font-semibold text-xl">{peerName}</h2>
          <p className="text-sm text-white/80" role="status">
            <CallStatusLine />
          </p>
          {active ? <CallKey /> : null}
        </header>
        <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-4">
          {peerVisible ? null : <ChatAvatar name={peerName} online={false} className="size-32 text-3xl shadow-2xl" />}
          {active && peerMuted ? (
            <p className="flex items-center gap-2 rounded-full bg-black/50 px-3 py-1.5 text-white/90 text-xs">
              <MicOff className="size-3.5" aria-hidden="true" />
              Микрофон собеседника выключен
            </p>
          ) : null}
        </div>
        <footer className="px-4 pt-4 pb-[calc(2.5rem+env(safe-area-inset-bottom))]">
          <CallFooter />
        </footer>
      </div>
    </dialog>
  );
}
