"use client";

import { useRef, useState } from "react";

import { CalendarPlus, ChevronDown, Plus, Radio, Video } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";
import { Spinner } from "@/components/ui/spinner";
import { newMeetingHref } from "@/features/calendar/domain/calendar-links";
import { Link, useRouter } from "@/lib/navigation";

import { startMeeting } from "../model/start-meeting";
import { NewBroadcastDialog } from "./broadcast/new-broadcast-dialog";

/**
 * «Начать сейчас» открывает комнату Gorbusha и входит в неё; встречу на потом планирует «Календарь». Загрузка записи
 * живёт в «Заметках» (meetings A9).
 */
export function NewMeetingButton({
  calendarHref = "/app/calendar",
  meetBase = "/app/meet",
}: {
  calendarHref?: string;
  meetBase?: string;
}) {
  const t = useTranslations("meetings");
  const tb = useTranslations("meetingBroadcast");
  const router = useRouter();
  const [starting, setStarting] = useState(false);
  const [broadcasting, setBroadcasting] = useState(false);
  // Один ключ на нажатие «Начать сейчас»: повтор после сбоя сети не создаст вторую комнату.
  const key = useRef<string | null>(null);

  async function start() {
    setStarting(true);
    const idempotencyKey = key.current ?? crypto.randomUUID();
    key.current = idempotencyKey;
    const path = await startMeeting(idempotencyKey, meetBase).catch(() => null);
    setStarting(false);
    if (path === null) {
      toast.error(t("startFailed"));
      return;
    }
    key.current = null;
    router.push(path);
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button className="max-md:w-full" disabled={starting}>
          {starting ? <Spinner data-icon="inline-start" /> : <Plus data-icon="inline-start" />}
          {t("newMeeting")}
          <ChevronDown data-icon="inline-end" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuGroup>
          <DropdownMenuItem onSelect={() => void start()}>
            <Video />
            {t("actions.startNow")}
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link href={newMeetingHref(calendarHref)}>
              <CalendarPlus />
              {t("actions.schedule")}
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setBroadcasting(true)}>
            <Radio />
            {tb("new.menu")}
          </DropdownMenuItem>
        </DropdownMenuGroup>
      </DropdownMenuContent>
      <NewBroadcastDialog open={broadcasting} onOpenChange={setBroadcasting} />
    </DropdownMenu>
  );
}
