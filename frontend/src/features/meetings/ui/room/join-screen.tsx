import { useEffect, useRef, useState } from "react";

import { ArrowRight } from "lucide-react";
import { useTranslations } from "use-intl";

import { GorbushaMark } from "@/components/gorbusha-mark";
import { GorbushaName } from "@/components/gorbusha-name";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { APP_CONFIG } from "@/config/app-config";

import { endLobbyRoom } from "../../model/end-lobby-room";
import type { LocalMedia } from "../../model/local-media";
import type { JoinFlow } from "../../model/use-join-flow";
import { CallMarks } from "./call-marks";
import { GuestNameForm } from "./guest-name-form";
import { SelfPreview } from "./self-preview";

type JoinPanelProps = Omit<JoinScreenProps, "media"> & { named: string; onNamed: (value: string) => void };

/** Правая часть лобби по шагу: имя гостя, готовая комната с отметками или ожидание сервера. */
function JoinPanel({ flow, named, onNamed, onName, onEnter, onLeave }: JoinPanelProps) {
  const t = useTranslations("meetingRoom");
  if (flow.step === "name")
    return (
      <GuestNameForm
        value={named}
        onChange={onNamed}
        problem={flow.problem}
        pending={false}
        onSubmit={() => onName(named)}
      />
    );
  if (flow.step !== "lobby" && flow.step !== "entering")
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        <span id="join-title" className="sr-only">
          {t("join.loading")}
        </span>
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-10 w-36" />
      </div>
    );
  const { room } = flow.joined;
  return (
    <div className="flex flex-col gap-6 lg:h-full">
      <div className="flex flex-col gap-3">
        <p className="inline-flex items-center gap-2 font-medium text-[10px] text-muted-foreground uppercase tracking-[0.28em]">
          <span className="size-1.5 rounded-full bg-foreground" />
          {t("join.ready")}
        </p>
        <h1
          id="join-title"
          dir="auto"
          className="text-balance font-semibold text-3xl leading-[1.02] tracking-[-0.04em] sm:text-4xl"
        >
          {room.title ?? t("untitled")}
        </h1>
      </div>
      <CallMarks marks={{ notes: room.notes_on, recording: room.recording }} />
      <div className="flex flex-1 items-center">
        {room.notes_on ? (
          <p className="w-full rounded-2xl border border-border bg-background/50 px-4 py-3 text-muted-foreground text-sm leading-relaxed max-md:hidden">
            {t("join.notesHint")}
          </p>
        ) : null}
      </div>
      <div className="mt-auto flex flex-col gap-2">
        <Button
          size="lg"
          className="h-12 w-full rounded-full text-sm"
          disabled={flow.step === "entering"}
          onClick={onEnter}
        >
          {flow.step === "entering" ? <Spinner data-icon="inline-start" /> : null}
          {t("join.enter")}
          {flow.step === "entering" ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
        </Button>
        <Button variant="ghost" className="h-9 rounded-full text-muted-foreground" onClick={onLeave}>
          {t("join.leave")}
        </Button>
      </div>
    </div>
  );
}

type JoinScreenProps = {
  flow: Exclude<JoinFlow, { step: "call" } | { step: "problem" }>;
  media: LocalMedia;
  onName: (name: string) => void;
  onEnter: () => void;
  onLeave: () => void;
};

/** Лобби: свой кадр и устройства; гость называет себя; перед входом видно, ведёт ли Leo заметки и идёт ли запись. */
export function JoinScreen({ flow, media, onName, onEnter, onLeave }: JoinScreenProps) {
  const [named, setNamed] = useState("");
  const entered = useRef(false);

  // Leaving the lobby by history closes the room the owner opened: no ghost "live" meeting remains.
  useEffect(() => {
    return () => {
      if (entered.current || flow.step !== "lobby") return;
      if (flow.joined.role !== "owner" || flow.joined.room_id === null) return;
      void endLobbyRoom(flow.joined.room_id).catch(() => undefined);
    };
  }, [flow]);

  const enter = () => {
    entered.current = true;
    onEnter();
  };
  return (
    <div className="relative flex min-h-dvh flex-col overflow-x-clip bg-background p-safe">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="mask-[radial-gradient(ellipse_at_center,black,transparent_78%)] absolute inset-0 bg-[linear-gradient(to_right,var(--border)_1px,transparent_1px),linear-gradient(to_bottom,var(--border)_1px,transparent_1px)] bg-size-[76px_76px] opacity-40" />
        <div className="absolute end-[-10%] -top-48 size-[38rem] rounded-full bg-primary/5 blur-[140px]" />
        <GorbushaMark className="absolute -end-32 top-1/2 size-[34rem] -translate-y-1/2 text-foreground/5" />
      </div>

      <header className="relative z-10 flex items-center px-4 py-5 sm:px-8">
        <div className="flex items-center gap-3">
          <GorbushaMark className="h-7" />
          <GorbushaName capHeight={18} />
        </div>
      </header>

      <main className="relative z-10 flex flex-1 items-center px-4 pb-10 sm:px-8">
        <div className="mx-auto grid w-full max-w-6xl items-start gap-8 lg:grid-cols-[minmax(0,1.2fr)_minmax(360px,0.8fr)] lg:items-stretch lg:gap-12">
          <SelfPreview media={media} />
          <section
            aria-labelledby="join-title"
            className="flex flex-col rounded-[2rem] border border-border bg-card/80 p-6 shadow-sm backdrop-blur sm:p-8 lg:h-[26rem]"
          >
            <JoinPanel flow={flow} named={named} onNamed={setNamed} onName={onName} onEnter={enter} onLeave={onLeave} />
          </section>
        </div>
      </main>

      <footer className="relative z-10 border-border border-t px-4 py-4 font-medium text-[10px] text-muted-foreground uppercase tracking-[0.22em] sm:px-8">
        <div className="mx-auto flex max-w-6xl items-center justify-between">
          <span>{APP_CONFIG.copyright}</span>
          <span className="text-foreground/35">
            <GorbushaName capHeight={10} />
          </span>
        </div>
      </footer>
    </div>
  );
}
