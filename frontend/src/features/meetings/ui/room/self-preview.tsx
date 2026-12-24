import { CameraOff, Mic, MicOff, RefreshCw, Video, VideoOff } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Toggle } from "@/components/ui/toggle";

import type { LocalMedia } from "../../model/local-media";
import { DeviceMenu } from "./device-menu";

const CONTROL =
  "size-10 rounded-full text-white hover:bg-white/15 aria-pressed:bg-white/15 data-[state=on]:bg-white/15 disabled:bg-transparent disabled:opacity-40";

/** Свой кадр в лобби: большой видеокейс, контролы поверх него, объяснение при отказе устройств. */
export function SelfPreview({ media }: { media: LocalMedia }) {
  const t = useTranslations("meetingRoom");
  const showVideo = media.access === "ready" && media.camera;
  return (
    <div className="relative aspect-video overflow-hidden rounded-[2rem] border border-border bg-black lg:aspect-auto lg:min-h-[26rem]">
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[linear-gradient(to_right,rgba(255,255,255,0.07)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.07)_1px,transparent_1px)] bg-size-[48px_48px] opacity-10"
      />
      {showVideo ? (
        <video
          ref={(element) => {
            if (element && element.srcObject !== media.stream) element.srcObject = media.stream;
          }}
          autoPlay
          muted
          playsInline
          className="absolute inset-0 size-full -scale-x-100 object-cover"
        />
      ) : (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 p-6 pb-24 text-center">
          <span className="grid size-16 place-items-center rounded-full border border-white/15 bg-white/5">
            <CameraOff aria-hidden="true" className="size-6 text-white/60" />
          </span>
          <p className="max-w-xs text-sm text-white/60">
            {t(`preview.${media.access === "ready" ? "cameraOff" : media.access}`)}
          </p>
          {media.access === "blocked" ? (
            <Button
              variant="outline"
              size="sm"
              className="border-white/20 bg-white/10 text-white hover:bg-white/15"
              onClick={media.retry}
            >
              <RefreshCw data-icon="inline-start" />
              {t("preview.retry")}
            </Button>
          ) : null}
        </div>
      )}
      <div className="absolute inset-x-0 bottom-4 flex justify-center">
        <div className="flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 p-1.5 backdrop-blur-md">
          <Toggle
            size="lg"
            pressed={media.mic}
            onPressedChange={media.setMic}
            disabled={media.access !== "ready"}
            aria-label={t("controls.mic")}
            className={CONTROL}
          >
            {media.mic ? <Mic aria-hidden="true" /> : <MicOff aria-hidden="true" />}
          </Toggle>
          <Toggle
            size="lg"
            pressed={media.camera}
            onPressedChange={media.setCamera}
            disabled={media.access !== "ready"}
            aria-label={t("controls.camera")}
            className={CONTROL}
          >
            {media.camera ? <Video aria-hidden="true" /> : <VideoOff aria-hidden="true" />}
          </Toggle>
          <DeviceMenu media={media} className={`${CONTROL} border-white/15 bg-white/5`} />
        </div>
      </div>
    </div>
  );
}
