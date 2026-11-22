import { DEMO_LOGINS, type DemoLogin } from "../domain/demo-logins";
import type { PortalRole } from "../domain/portal-role";

/*
 * Учётные записи примерного API. Пароли не сравниваются как строки: хранится SHA-256 с солью, как подобие
 * bcrypt настоящего сервера; настоящий бэкенд использует bcrypt и не хранит открытый пароль.
 */
const SALT = "shosai-demo-v1";
const ACCOUNT_KEY = "shosai-demo-account";
const PASSWORDS_KEY = "shosai-demo-passwords";
const RESETS_KEY = "shosai-demo-resets";

type Store = Record<string, string>;

function read(key: string): Store {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) ?? "{}");
    return typeof value === "object" && value !== null ? (value as Store) : {};
  } catch {
    return {};
  }
}

function write(key: string, value: Store): void {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Приватный режим без хранилища: сессия живёт до перезагрузки, как и раньше.
  }
}

export const normalizeEmail = (email: string) => email.trim().toLocaleLowerCase();

export function accountOf(email: string): DemoLogin | null {
  const normalized = normalizeEmail(email);
  return DEMO_LOGINS.find((account) => account.email === normalized) ?? null;
}

export async function hashPassword(password: string): Promise<string> {
  const data = new TextEncoder().encode(`${SALT}:${password}`);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Пароль подходит аккаунту; для неизвестного адреса всё равно считается хеш, чтобы ответ не выдавал его. */
export async function passwordMatches(email: string, password: string): Promise<boolean> {
  const account = accountOf(email);
  const submitted = await hashPassword(password);
  if (!account) return false;
  const changed = read(PASSWORDS_KEY)[account.email] ?? (await hashPassword(account.password));
  return submitted === changed;
}

export async function changePassword(email: string, password: string): Promise<void> {
  const account = accountOf(email);
  if (!account) return;
  const passwords = read(PASSWORDS_KEY);
  passwords[account.email] = await hashPassword(password);
  write(PASSWORDS_KEY, passwords);
}

export function issueResetToken(email: string): string | null {
  const account = accountOf(email);
  if (!account) return null;
  const token = `demo-${crypto.randomUUID().replaceAll("-", "").slice(0, 24)}`;
  const resets = read(RESETS_KEY);
  resets[token] = account.email;
  write(RESETS_KEY, resets);
  return token;
}

export function resetTokenFor(email: string): string | null {
  const account = accountOf(email);
  if (!account) return null;
  const resets = read(RESETS_KEY);
  return Object.entries(resets).find(([, value]) => value === account.email)?.[0] ?? null;
}

/** Новый пароль по одноразовой ссылке; токен исчезает после использования. */
export async function resetPassword(token: string, password: string): Promise<boolean> {
  const resets = read(RESETS_KEY);
  const email = resets[token];
  if (!email || password.length < 8) return false;
  await changePassword(email, password);
  delete resets[token];
  write(RESETS_KEY, resets);
  return true;
}

export function currentAccount(): DemoLogin | null {
  let email = "";
  try {
    email = localStorage.getItem(ACCOUNT_KEY) ?? "";
  } catch {
    return null;
  }
  return email ? accountOf(email) : null;
}

export function setCurrentAccount(email: string | null): void {
  try {
    if (email === null) localStorage.removeItem(ACCOUNT_KEY);
    else localStorage.setItem(ACCOUNT_KEY, normalizeEmail(email));
  } catch {
    // Без хранилища сессия не выживет перезагрузку; вход всё равно работает.
  }
}

export function rolesOf(account: DemoLogin | null): PortalRole[] {
  return account ? [...account.roles] : [];
}
