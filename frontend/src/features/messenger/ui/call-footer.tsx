import { useState } from "react";

import { Mic, MicOff, Phone, PhoneOff, SwitchCamera, Video, VideoOff } from "lucide-react";

import { acceptCall, declineCall, hangUp, toggleMute } from "../model/call";
import { flipCamera, toggleCamera } from "../model/call-camera";
import { useCallStore } from "../model/call-state";
import { CallButton } from "./call-button";

/** Две камеры бывают у телефона и планшета; у компьютера переключать нечего. */
const isTouch = () => window.matchMedia("(pointer: coarse)").matches;

function TalkingButtons() {
  const muted = useCallStore((state) => state.muted);
  const cameraOn = useCallStore((state) => state.cameraOn);
  const [touch] = useState(isTouch);
  return (
    <>
      <CallButton label={muted ? "Включить звук" : "Без звука"} tone={muted ? "pressed" : "glass"} onClick={toggleMute}>
        {muted ? <MicOff aria-hidden="true" /> : <Mic aria-hidden="true" />}
      </CallButton>
      <CallButton
        label={cameraOn ? "Выключить камеру" : "Включить камеру"}
        tone={cameraOn ? "pressed" : "glass"}
        onClick={() => void toggleCamera()}
      >
        {cameraOn ? <Video aria-hidden="true" /> : <VideoOff aria-hidden="true" />}
      </CallButton>
      {cameraOn && touch ? (
        <CallButton label="Сменить камеру" onClick={() => void flipCamera()}>
          <SwitchCamera aria-hidden="true" />
        </CallButton>
      ) : null}
      <CallButton label="Завершить" tone="danger" onClick={hangUp}>
        <PhoneOff aria-hidden="true" />
      </CallButton>
    </>
  );
}

/** Кнопки звонка: принять или отклонить, затем микрофон, камера и завершение. */
export function CallFooter() {
  const status = useCallStore((state) => state.status);
  if (status === "incoming") {
    return (
      <div className="flex items-start justify-center gap-16">
        <CallButton label="Отклонить" tone="danger" onClick={declineCall}>
          <PhoneOff aria-hidden="true" />
        </CallButton>
        <CallButton label="Принять" tone="success" onClick={() => void acceptCall()}>
          <Phone aria-hidden="true" />
        </CallButton>
      </div>
    );
  }
  return (
    <div className="flex items-start justify-center gap-3 sm:gap-5">
      {status === "active" ? (
        <TalkingButtons />
      ) : (
        <CallButton label="Отменить" tone="danger" onClick={hangUp}>
          <PhoneOff aria-hidden="true" />
        </CallButton>
      )}
    </div>
  );
}
