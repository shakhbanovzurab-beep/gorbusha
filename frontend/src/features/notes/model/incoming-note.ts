/*
 * Ожидание заметки после звонка: её карточка появляется с небольшим запозданием, когда комната уже закрылась,
 * поэтому списки встреч и заметок продолжают опрашивать сервер, пока она не появится или окно не истечёт.
 */

const WAIT_MS = 120_000;
const CLOCK_SKEW_MS = 10_000;

let expected: { since: number; until: number } | null = null;

/** Звонок закончился: ждём новую карточку встречи в списках до двух минут. */
export function expectCallNote() {
  const now = Date.now();
  expected = { since: now, until: now + WAIT_MS };
}

/** Идёт ли ещё окно ожидания новой карточки. */
export function callNoteExpected(): boolean {
  if (expected === null) return false;
  if (Date.now() >= expected.until) {
    expected = null;
    return false;
  }
  return true;
}

/** Карточка новой встречи появилась (или уже пишется) — окно ожидания больше не нужно. */
export function callNoteArrived(cards: readonly { startedAt: string; notes: string }[]) {
  if (expected === null) return;
  const since = expected.since - CLOCK_SKEW_MS;
  if (cards.some((card) => card.notes === "processing" || Date.parse(card.startedAt) >= since)) expected = null;
}
