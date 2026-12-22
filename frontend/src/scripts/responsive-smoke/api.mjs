// API, на который проверка адаптивности отвечает сама: вошедший человек с нужной ролью, остальное — по контракту.
import { responseSchema, sample } from "./sample.mjs";

const HOMES = { supplier: "/app/dashboard", store: "/store/dashboard", admin: "/admin/dashboard" };

const GUEST = /\/v1\/(auth\/refresh|me|admin\/session)$/;

const TOOLS = ["meetings", "mail", "calendar", "kanban", "whiteboards", "files"];

const LOOK = { palette: "default", accent: "palette", font: "geist" };

const pick = (values) => (index) => values[index % values.length];
const saleStatus = pick(["paid", "pending", "refunded"]);
const orderStatus = pick(["sent", "processing", "packed", "shipped", "delivered", "cancelled"]);
const accountStatus = pick(["active", "pending", "paused"]);
const supportStatus = pick(["open", "pending", "resolved"]);

const supportThread = (index) => ({ channel: "web", status: supportStatus(index), priority: "high" });

/** Поля, у которых в контракте просто строка или словарь, а экран ждёт одно из известных значений. */
const overridesFor = (role, theme) => ({
  Me: () => ({ language: "ru", timezone_auto: false, work_role: "Закупки", avatar_url: null }),
  PortalAccessView: () => ({ role, roles: [role], home: HOMES[role] }),
  ToolModulesView: () => ({ modules: Object.fromEntries(TOOLS.map((tool) => [tool, true])) }),
  AppearanceOut: () => ({
    interface_font_size: 14,
    code_font_size: 12,
    reduced_motion: "on",
    theme_mode: theme,
    separate_themes: false,
    light: LOOK,
    dark: LOOK,
    streamer_mode: false,
    diff_markers: "color",
    phone_tabs: {
      supplier: ["dashboard", "products", "stores", "orders", "messages"],
      store: ["dashboard", "products", "orders", "sales", "messages"],
      admin: ["dashboard", "users", "ai-models", "support", "complaints"],
    },
  }),
  SaleOut: (index) => ({ channel: "telegram", status: saleStatus(index) }),
  OrderOut: (index) => ({ status: orderStatus(index), source: "cabinet", payment: "pending" }),
  ShopOrderOut: (index) => ({ status: orderStatus(index), payment: "pending" }),
  PublicStoreOut: (index) => ({ status: accountStatus(index) }),
  MarketSupplierOut: (index) => ({ status: accountStatus(index), categories: ["phones", "audio"], rating: 4.8 }),
  SupportConversationOut: supportThread,
  SupportConversationDetailOut: supportThread,
  PastSupportConversationOut: (index) => ({ status: supportStatus(index) }),
  SupportTicketOut: (index) => ({ status: pick(["open", "awaiting_you", "resolved"])(index) }),
  ConversationMessageOut: (index) => ({
    kind: "text",
    from_me: index % 2 === 0,
    body: { text: index % 3 === 0 ? "Добрый день! Есть iPhone 17 Pro Max?" : "Отгрузим завтра до 12:00, счёт пришлю." },
    attachments: [],
  }),
});

/** Инструменты включены и до ответа сервера: охрана маршрута читает копию браузера. */
const enableTools = (tools) => {
  const modules = JSON.stringify(Object.fromEntries(tools.map((tool) => [tool, true])));
  for (const panel of ["dashboard", "store"]) localStorage.setItem(`gorbusha.modules.v2.${panel}`, modules);
};

/** Отвечает на все запросы API контекста; `missing` собирает пути, которых нет в контракте. */
export async function answerApi(context, { role, theme = "light" }) {
  const overrides = overridesFor(role, theme);
  const missing = new Set();
  await context.addInitScript(enableTools, TOOLS);
  await context.route(/\/(v1|api)\//, async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (request.resourceType() === "script") return route.continue();
    if (pathname === "/v1/auth/refresh" && role !== "guest")
      return route.fulfill({ json: { access_token: "token", expires_in: 900, token_type: "bearer" } });
    // Гость: ни сессии, ни профиля.
    if (role === "guest" && GUEST.test(pathname))
      return route.fulfill({ status: 401, json: { error: { code: "unauthorized" } } });
    const found = responseSchema(request.method().toLowerCase(), pathname);
    if (!found?.schema) {
      if (!found) missing.add(`${request.method()} ${pathname}`);
      return route.fulfill({ status: found ? 204 : 404, json: found ? undefined : { error: { code: "not_found" } } });
    }
    return route.fulfill({ status: found.status, json: sample(found.schema, overrides) });
  });
  return missing;
}
