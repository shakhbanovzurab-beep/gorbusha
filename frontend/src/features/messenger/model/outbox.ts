import type { Message } from "../domain/types";

/** Неотправленное сообщение на диске: переживает перезагрузку вкладки и закрытое приложение. */
export interface OutboxRecord {
  clientId: string;
  accountId: string;
  chatId: string;
  /** Вкладка, которая его отправляет: пока она жива, другая его не трогает. */
  tab: string;
  message: Message;
}

const DATABASE = "gorbusha-messenger";
const STORE = "outbox";
const TAB = crypto.randomUUID();
let database: Promise<IDBDatabase> | null = null;

const lockOf = (tab: string) => `gorbusha-messenger-tab:${tab}`;

function settled<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("indexeddb"));
  });
}

function opened(): Promise<IDBDatabase> {
  database ??= new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE, { keyPath: "clientId" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("indexeddb"));
  });
  return database;
}

/** Работа с очередью на диске. Диска может не быть (приватный режим, квота): тогда очередь живёт в памяти. */
async function inStore<T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T>): Promise<T | null> {
  try {
    const store = (await opened()).transaction(STORE, mode).objectStore(STORE);
    return await settled(work(store));
  } catch {
    database = null;
    return null;
  }
}

/** Запомнить сообщение до ответа сервера; ссылка на локальное превью живёт только в этой вкладке. */
export async function keep(accountId: string, chatId: string, message: Message): Promise<void> {
  const clientId = message.clientId ?? message.id;
  const record: OutboxRecord = { clientId, accountId, chatId, tab: TAB, message };
  await inStore("readwrite", (store) => store.put(record));
}

export async function forget(clientId: string): Promise<void> {
  await inStore("readwrite", (store) => store.delete(clientId));
}

/** Выход из аккаунта: чужих неотправленных сообщений на устройстве не остаётся. */
export async function clearOutbox(): Promise<void> {
  await inStore("readwrite", (store) => store.clear());
}

/** Держать замок, пока вкладка жива: по нему другие вкладки видят, что её очередь занята. */
export function holdOutbox(): void {
  void navigator.locks?.request(lockOf(TAB), () => new Promise<void>(() => undefined)).catch(() => undefined);
}

/** Неотправленное этого аккаунта, которое осталось от закрытых вкладок. */
export async function abandoned(accountId: string): Promise<OutboxRecord[]> {
  const records = ((await inStore("readonly", (store) => store.getAll())) ?? []) as OutboxRecord[];
  const held = new Set(((await navigator.locks?.query())?.held ?? []).map((lock) => lock.name));
  return records
    .filter((record) => record.accountId === accountId && record.tab !== TAB && !held.has(lockOf(record.tab)))
    .sort((left, right) => left.message.at - right.message.at);
}
