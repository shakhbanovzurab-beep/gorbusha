import { usePollingResource } from "@/hooks/use-polling-resource";
import { createPollingResource } from "@/lib/polling-resource";
import { inDomain } from "@/lib/resource-domains";

import { notesApi } from "../api/notes-api";
import { isBusyCard } from "../domain/library";
import { callNoteArrived, callNoteExpected } from "./incoming-note";
import { cardOf } from "./library-cards";

// Главной нужны четыре последние встречи: страница сервера ровно такого размера, а не первая страница библиотеки.
const RECENT = 4;

async function recentCards(limit: number) {
  const cards = (await notesApi.page({ limit })).items.map(cardOf);
  callNoteArrived(cards);
  return cards;
}

const recentResource = inDomain(
  "notes",
  createPollingResource(
    () => recentCards(RECENT),
    (cards) => cards.some(isBusyCard) || callNoteExpected(),
  ),
);

/** Последние встречи человека для главной; обновляются сами, пока какая-то из них пишется. */
export const useRecentNotes = () => usePollingResource(recentResource);

/**
 * Последние записи страницей библиотеки — для раздела «Встречи» (слайс meetings, ADR 0057): идущие, недавние и
 * прошедшие встречи там — записи «Заметок». Раздел опрашивает их сам, пока какая-то идёт или пишется.
 */
export const recentRecordings = (limit: number) => recentCards(limit);
