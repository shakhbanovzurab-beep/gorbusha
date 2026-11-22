// Сессия разработки (`npm run dev` без бэкенда): вход по почте и паролю из DEMO_LOGINS, refresh переживает
// перезагрузку через localStorage, выход закрывает сессию. В production-сборку моки не попадают.

import {
  accountOf,
  currentAccount,
  normalizeEmail,
  passwordMatches,
  rolesOf,
  setCurrentAccount,
} from "./demo-accounts";
import { applyPatch, demoMe } from "./demo-person";

const DEMO_TOKEN = "demo-access-token";
const unauthorized = (code: string) => Response.json({ error: { code }, detail: code }, { status: 401 });

/** Токены демо-сессии; вход любым способом открывает её. */
export function demoSession() {
  if (currentAccount() === null) setCurrentAccount("supplier@shosai.tech");
  return { access_token: DEMO_TOKEN, expires_in: 1800, token_type: "bearer", csrf_token: "mock-csrf" };
}

const session = () => Response.json(demoSession());

const meOf = () => {
  const account = currentAccount();
  const me = demoMe();
  return account ? { ...me, email: account.email, full_name: account.name } : me;
};

export const loginRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { email?: string; password?: string };
    const email = normalizeEmail(String(body.email ?? ""));
    const matches = await passwordMatches(email, String(body.password ?? ""));
    if (!matches || accountOf(email) === null) return unauthorized("invalid_credentials");
    setCurrentAccount(email);
    return session();
  },
};

export const refreshRoute = {
  POST() {
    return currentAccount() === null ? unauthorized("refresh_missing") : session();
  },
};

export const logoutRoute = {
  POST() {
    setCurrentAccount(null);
    return Response.json({ status: "ok" });
  },
};

export const meRoute = {
  GET(request: Request) {
    if (request.headers.get("authorization") !== `Bearer ${DEMO_TOKEN}`) return unauthorized("token_invalid");
    return Response.json(meOf());
  },
  async PATCH(request: Request) {
    const changed = applyPatch((await request.json()) as Parameters<typeof applyPatch>[0]);
    const account = currentAccount();
    return Response.json(account ? { ...changed, email: account.email, full_name: account.name } : changed);
  },
};

const adminRoles = () => rolesOf(currentAccount()).includes("admin");

export const adminSessionRoute = {
  GET() {
    return adminRoles()
      ? Response.json({ business_time_zone: "Europe/Moscow" })
      : Response.json({ error: { code: "admin_sign_in_required", request_id: "mock-request" } }, { status: 401 });
  },
  async POST(request: Request) {
    const body = (await request.json()) as { username?: string; password?: string };
    const email = normalizeEmail(String(body.username ?? ""));
    if (!(await passwordMatches(email, String(body.password ?? ""))) || !rolesOf(accountOf(email)).includes("admin"))
      return unauthorized("invalid_credentials");
    setCurrentAccount(email);
    return new Response(null, { status: 204 });
  },
  DELETE() {
    setCurrentAccount(null);
    return new Response(null, { status: 204 });
  },
};
