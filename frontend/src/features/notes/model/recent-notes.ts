import { notesApi } from "../api/notes-api";
import { callNoteArrived } from "./incoming-note";
import { cardOf } from "./library-cards";

async function recentCards(limit: number) {
  const cards = (await notesApi.page({ limit })).items.map(cardOf);
  callNoteArrived(cards);
  return cards;
}

/**
 * Последние записи страницей библиотеки — для раздела «Встречи» (слайс meetings, ADR 0057): идущие, недавние и
 * прошедшие встречи там — записи «Заметок». Раздел опрашивает их сам, пока какая-то идёт или пишется.
 */
export const recentRecordings = (limit: number) => recentCards(limit);
