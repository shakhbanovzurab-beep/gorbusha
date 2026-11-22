import { ROLE_HOME } from "../domain/portal-role";
import { currentAccount, issueResetToken, resetTokenFor } from "./demo-accounts";

const DEMO_TOKEN = "demo-access-token";
const unauthorized = () => Response.json({ error: { code: "token_invalid" } }, { status: 401 });

/** Роль текущего аккаунта: по ней охрана маршрутов решает, какой интерфейс открыт человеку. */
export const accessRoleRoute = {
  GET(request: Request) {
    if (request.headers.get("authorization") !== `Bearer ${DEMO_TOKEN}`) return unauthorized();
    const account = currentAccount();
    if (!account) return unauthorized();
    const role = account.roles[0];
    return Response.json({ role, roles: account.roles, home: ROLE_HOME[role] });
  },
};

/** Письмо со ссылкой: ответ одинаковый, есть ли аккаунт, — как на сервере. */
export const forgotRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { email?: string };
    issueResetToken(String(body.email ?? ""));
    return new Response(null, { status: 202 });
  },
};

/** Только для разработки: ссылка из «письма», чтобы сброс можно было пройти без почты. */
export const demoResetRoute = {
  GET(request: Request) {
    const email = new URL(request.url).searchParams.get("email") ?? "";
    const token = resetTokenFor(email);
    return token ? Response.json({ token }) : Response.json({ error: { code: "not_found" } }, { status: 404 });
  },
};
