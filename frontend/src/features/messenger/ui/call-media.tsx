// biome-ignore-all lint/a11y/useMediaCaption: живой звонок: звук обязателен, субтитры к потоку неприменимы.
import { useEffect, useRef } from "react";

import { cn } from "cn";
import { Volume2 } from "lucide-react";

import { useCallStore } from "../model/call-state";

/** Показать поток; звук браузер может не дать включить без нажатия — тогда об этом говорит кнопка. */
function usePlayback<T extends HTMLMediaElement>(stream: MediaStream | null, audible: boolean) {
  const element = useRef<T>(null);
  useEffect(() => {
    const media = element.current;
    if (!media) return;
    media.srcObject = stream;
    if (stream === null) return;
    media.play().then(
      () => audible && useCallStore.setState({ soundBlocked: false }),
      (error: unknown) => {
        if (audible && error instanceof DOMException && error.name === "NotAllowedError")
          useCallStore.setState({ soundBlocked: true });
      },
    );
  }, [stream, audible]);
  return element;
}

/** Звук собеседника: отдельно от картинки, поэтому не прерывается, когда меняется поверхность звонка. */
export function CallSound() {
  const remoteStream = useCallStore((state) => state.remoteStream);
  const blocked = useCallStore((state) => state.soundBlocked);
  const audio = usePlayback<HTMLAudioElement>(remoteStream, true);
  const unblock = () => {
    void audio.current?.play().then(() => useCallStore.setState({ soundBlocked: false }));
  };
  return (
    <>
      {/* Живой звонок: субтитров у потока нет. */}
      {/* react-doctor-disable-next-line react-doctor/media-has-caption */}
      <audio ref={audio} />
      {blocked ? (
        <button
          type="button"
          onClick={unblock}
          className="fixed inset-x-0 top-1/2 z-[90] mx-auto flex w-fit items-center gap-2 rounded-full bg-white px-5 py-3 font-medium text-sm text-zinc-950 shadow-xl focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-white/50"
        >
          <Volume2 className="size-5" aria-hidden="true" />
          Включить звук собеседника
        </button>
      ) : null}
    </>
  );
}

export function PeerVideo({ className }: { className?: string }) {
  const stream = useCallStore((state) => state.remoteStream);
  const video = usePlayback<HTMLVideoElement>(stream, false);
  return <video ref={video} muted playsInline aria-label="Видео собеседника" className={className} />;
}

export function OwnVideo({ className }: { className?: string }) {
  const stream = useCallStore((state) => state.localStream);
  const front = useCallStore((state) => state.frontCamera);
  const video = usePlayback<HTMLVideoElement>(stream, false);
  return (
    <video ref={video} muted playsInline aria-label="Ваше видео" className={cn(front && "-scale-x-100", className)} />
  );
}
