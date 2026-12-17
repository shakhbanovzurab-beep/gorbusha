"use client";

import { addMinutes } from "date-fns";

import { isServed } from "@/config/unserved-slices";
import { isBusyCard, type MeetingCard } from "@/features/notes/domain/library";
import { callNoteExpected } from "@/features/notes/model/incoming-note";
import { recentRecordings } from "@/features/notes/model/recent-notes";
import { usePollingResource } from "@/hooks/use-polling-resource";
import { createPollingResource } from "@/lib/polling-resource";
import { inDomain } from "@/lib/resource-domains";

import { type OwnedRoom, roomApi } from "../api/room-api";
import type { Meeting } from "../domain/meeting";
import { roomPathOf } from "./start-meeting";

/** Свои комнаты Gorbusha отвечают (meetings A10): «Новая встреча» и идущие звонки. */
export const ROOMS_SERVED = isServed("meetings");
/**
 * Calendar events with rooms are not wired into this section yet: no scheduled meetings,
 * no «Предстоящие» filter and no plan of the day. The section is the live rooms and the
 * recordings from Notes only.
 */
export const SCHEDULE_SERVED = false;
// Записи — страница библиотеки «Заметок»: идущие, «Недавние» и «Прошедшие» раздела.
const RECORDINGS = 50;

/** Запись «Заметок» как встреча: идёт, пока её не закончили; итог Leo — когда заметки готовы. */
export function meetingOfRecording(card: MeetingCard): Meeting {
  return {
    id: `note-${card.id}`,
    title: card.title,
    start: card.startedAt,
    end: addMinutes(new Date(card.startedAt), card.durationMinutes).toISOString(),
    source: card.source === "import" ? "upload" : "recording",
    joinUrl: null,
    location: null,
    participants: card.participantNames.map((name) => ({ name })),
    recap:
      card.notes === "ready" && card.summary
        ? { noteId: card.id, summary: card.summary, tasks: card.actionItems, decisions: null }
        : null,
    recording: { noteId: card.id, live: card.status === "active", busy: isBusyCard(card) },
  };
}

// Recordings are the Notes library: the meetings section never carries sample data.
async function recordings(): Promise<Meeting[]> {
  return (await recentRecordings(RECORDINGS)).map(meetingOfRecording);
}

async function scheduled(): Promise<Meeting[]> {
  return [];
}

/** Идущий звонок своей комнаты как встреча раздела: вход — её страница в кабинете. */
export function meetingOfRoom(room: OwnedRoom): Meeting {
  const start = room.call?.started_at ?? room.created_at;
  return {
    id: `room-${room.id}`,
    title: room.title ?? "",
    start,
    end: start,
    source: "gorbusha",
    joinUrl: roomPathOf(room.link),
    location: null,
    participants: [],
    recap: null,
    recording: null,
    endless: true,
  };
}

// A live room comes from the meetings API; there is no sample fallback in production.
async function liveRooms(): Promise<Meeting[]> {
  return ROOMS_SERVED ? (await roomApi.live()).map(meetingOfRoom) : [];
}

/**
 * Встречи раздела (домен `meetings`: его перечитывает и одобренное действие Leo): записи «Заметок» и, пока у meetings нет API, их образцы. Опрашивается, пока запись идёт или
 * её заметки пишутся, — так идущая встреча сама переходит в прошедшие с итогом Leo.
 */
export const meetingsResource = inDomain(
  "meetings",
  createPollingResource(
    async () => {
      const [plans, recorded, rooms] = await Promise.all([scheduled(), recordings(), liveRooms()]);
      return [...rooms, ...plans, ...recorded];
    },
    (meetings) =>
      meetings.some((meeting) => meeting.recording?.busy === true || meeting.endless === true) || callNoteExpected(),
  ),
);

/** The shop's meetings: the account's live rooms on the API, its samples on the mock. */
const storeMeetingsResource = inDomain(
  "meetings",
  createPollingResource(
    async () => {
      if (!ROOMS_SERVED) return [];
      return (await roomApi.live()).map(meetingOfRoom);
    },
    (meetings) => meetings.some((meeting) => meeting.endless === true),
  ),
);

export const meetingsResourceFor = (scope: "app" | "store") =>
  scope === "store" ? storeMeetingsResource : meetingsResource;

export const useMeetings = (scope: "app" | "store" = "app") => usePollingResource(meetingsResourceFor(scope));
