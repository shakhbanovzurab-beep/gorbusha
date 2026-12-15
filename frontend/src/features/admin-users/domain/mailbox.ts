import type { OpenedMailbox } from "./contract";

// Домен ящиков аккаунтов: TIMEWEB_MAIL_DOMAIN бэкенда; адрес из ответа сервера всегда точнее этой подписи.
export const MAILBOX_DOMAIN = "gorbusha.tech";

// Правило бэкенда (mail/domain/addresses.py): 2–40 символов, латиница, цифры, «.», «_», «-», не с краю.
const MAILBOX_NAME = /^[a-z0-9][a-z0-9._-]{0,38}[a-z0-9]$/;

/** Пустое имя допустимо: ящик назовут по компании. Иначе — текст ошибки или null. */
export function mailboxNameProblem(name: string): string | null {
  if (name === "") return null;
  if (!MAILBOX_NAME.test(name) || name.includes(".."))
    return "Латиница, цифры, точка, дефис и подчёркивание; от 2 до 40 символов, не с точки или дефиса.";
  return null;
}

// Отказы формы открытия аккаунта по кодам бэкенда (ADR 0008, ADR 0095).
const OPENING_PROBLEMS: Readonly<Record<string, string>> = {
  email_registered: "Этот email уже занят другим аккаунтом.",
  email_invalid: "Email указан с ошибкой.",
  payment_for_stores_only: "Ожидать оплаты может только магазин.",
  mailbox_taken: "Такой почтовый ящик уже существует — выберите другое имя.",
  mailbox_reserved: "Это имя ящика служебное — выберите другое.",
  mailbox_invalid: "Имя ящика: латиница, цифры, точка, дефис и подчёркивание.",
  mailbox_provider_unavailable: "Почта Timeweb сейчас недоступна — аккаунт не создан, попробуйте позже.",
};

/** Текст отказа для кода или null, если для кода нет слов. */
export function openingProblem(code: string | null): string | null {
  return code ? (OPENING_PROBLEMS[code] ?? null) : null;
}

// Причины, по которым ящик создан не полностью: аккаунт уже открыт, ящик можно довести позже.
const MAILBOX_ERRORS: Readonly<Record<string, string>> = {
  smtp_unreachable: "Письма принимаются, но отправка пока недоступна: сервер не достучался до SMTP Timeweb.",
  imap_unreachable: "Ящик создан, но вход по IMAP не прошёл — повторите подключение позже.",
  mailbox_taken: "Имя ящика заняли в последний момент — ящик не создан.",
  provider_refused: "Timeweb отказал: проверьте токен API.",
  provider_busy: "Timeweb перегружен — ящик не создан, повторите позже.",
  provider_unreachable: "Timeweb не ответил — ящик не создан, повторите позже.",
  provider_unavailable: "Почта платформы не настроена — ящик не создан.",
  provider_no_funds: "На балансе Timeweb нет денег — ящик не создан. Пополните баланс и повторите создание ящика.",
  mailbox_missing: "Ящика нет у Timeweb — его удалили или он не был создан. Повторите создание ящика.",
  mailbox_name_unavailable: "Timeweb не даёт создать ящик с этим именем — попробуйте позже или другое имя.",
  provider_error: "Timeweb ответил ошибкой — ящик не создан, повторите позже.",
};

/** Итог создания ящика для уведомления администратору. */
export function mailboxSummary(mailbox: OpenedMailbox | null): string | null {
  if (mailbox === null) return null;
  const problem = mailbox.error ? (MAILBOX_ERRORS[mailbox.error] ?? `Ошибка почты: ${mailbox.error}.`) : null;
  if (mailbox.status === "ready" && mailbox.address)
    return problem ? `Ящик ${mailbox.address}. ${problem}` : `Ящик ${mailbox.address} создан и подключён.`;
  return problem ?? "Почтовый ящик не создан.";
}
