// biome-ignore-all lint/a11y/useMediaCaption: живой звонок: звук обязателен, субтитры к потоку неприменимы.
"use client";

import { useEffect, useRef } from "react";

import { useCallStore } from "../model/call";

/** Медиа звонка: удалённый поток и, для видео, собственный предпросмотр. */
export function CallMedia() {
  const status = useCallStore((state) => state.status);
  const video = useCallStore((state) => state.media === "video");
  const remoteStream = useCallStore((state) => state.remoteStream);
  const localStream = useCallStore((state) => state.localStream);
  const remoteVideo = useRef<HTMLVideoElement>(null);
  const remoteAudio = useRef<HTMLAudioElement>(null);
  const localVideo = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    if (remoteVideo.current) remoteVideo.current.srcObject = remoteStream;
    if (remoteAudio.current) remoteAudio.current.srcObject = remoteStream;
    if (localVideo.current) localVideo.current.srcObject = localStream;
  }, [remoteStream, localStream]);

  if (status !== "active") return null;
  if (!video) {
    return (
      <>
        {/* Звонок: звук обязателен, субтитры к потоку неприменимы. */}
        {/* react-doctor-disable-next-line react-doctor/media-has-caption, react-doctor/no-autoplay-without-muted */}
        <audio ref={remoteAudio} autoPlay />
      </>
    );
  }

  return (
    <>
      {/* Живой звонок: звук обязателен, субтитры к потоку неприменимы. */}
      {/* react-doctor-disable-next-line react-doctor/media-has-caption, react-doctor/no-autoplay-without-muted */}
      <video ref={remoteVideo} autoPlay playsInline className="absolute inset-0 size-full object-cover" />
      <video
        ref={localVideo}
        autoPlay
        playsInline
        muted
        className="absolute end-4 top-24 z-10 h-44 w-32 rounded-2xl border border-white/20 bg-black object-cover shadow-2xl"
      />
    </>
  );
}
