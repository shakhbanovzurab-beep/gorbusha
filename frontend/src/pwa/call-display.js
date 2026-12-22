// Как service worker показывает звонок. Чистые функции без self, чтобы правила проверялись тестами.

export const ANSWER = "answer";
export const DECLINE = "decline";

// Сервер пишет уведомления по-русски или по-английски; кнопки и просроченный вызов — на тех же языках.
const WORDS = {
  ru: { answer: "Ответить", decline: "Отклонить", missed: "Пропущенный звонок" },
  en: { answer: "Answer", decline: "Decline", missed: "Missed call" },
};

const wordsFor = (language) => (language?.toLowerCase().startsWith("ru") ? WORDS.ru : WORDS.en);

/** Телефон был выключен, и push дошёл позже: звонок, который уже не звонит, показывается пропущенным. */
export function callPhase(call, now) {
  return call.phase === "ringing" && call.until !== null && call.until <= now ? "missed" : call.phase;
}

/**
 * Параметры карточки звонка поверх обычных. У всех фаз один тег, поэтому пропущенный заменяет входящий.
 * Кнопки, вибрацию и `requireInteraction` понимают Chromium и Android; iOS показывает обычную карточку.
 */
export function callOptions(payload, base, { now, language }) {
  const words = wordsFor(language);
  const phase = callPhase(payload.call, now);
  const data = { ...base.data, call: { id: payload.call.id, phase } };
  if (phase === "over") return { ...base, data, renotify: false, silent: true };
  if (phase === "missed") {
    return { ...base, data, body: payload.call.phase === "ringing" ? words.missed : base.body };
  }
  return {
    ...base,
    data,
    requireInteraction: true,
    vibrate: [400, 200, 400, 1_000, 400, 200, 400],
    actions: [
      { action: ANSWER, title: words.answer },
      { action: DECLINE, title: words.decline },
    ],
  };
}

/** Куда ведёт нажатие: на звонок, сразу в разговор или к отказу. Пропущенный открывает переписку. */
export function callPath(url, data, action) {
  if (data?.call?.phase !== "ringing" || (action !== ANSWER && action !== DECLINE)) return url;
  return `${url}${url.includes("?") ? "&" : "?"}${action}=1`;
}
