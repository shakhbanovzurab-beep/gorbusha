// The API the appearance smoke test answers itself: a signed-in person with both panels and their appearance.

const DEFAULTS = {
  interface_font_size: 14,
  code_font_size: 12,
  reduced_motion: "system",
  theme_mode: "light",
  separate_themes: false,
  light: { palette: "default", accent: "palette", font: "geist" },
  dark: { palette: "default", accent: "palette", font: "geist" },
  streamer_mode: false,
  diff_markers: "color",
  phone_tabs: {
    supplier: ["dashboard", "products", "stores", "orders", "messages"],
    store: ["dashboard", "products", "orders", "sales", "messages"],
    admin: ["dashboard", "users", "ai-models", "support", "complaints"],
  },
};

const ME = {
  id: "00000000-0000-4000-8000-000000000001",
  email: "anna@example.com",
  full_name: "Anna Petrova",
  display_name: null,
  work_role: null,
  avatar_url: null,
  language: "ru",
  timezone: "Europe/Moscow",
  timezone_auto: false,
  country: "RU",
  consents: { personal_data: true, cross_border: true, marketing: false, improve_models: false, share_location: false },
  created_at: "2026-01-01T00:00:00Z",
  accounts: [],
};

const json = (route, body, status = 200) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

/** Составные поля: сервер меняет в них только названное. */
const MERGED = new Set(["light", "dark", "phone_tabs"]);

function merge(appearance, patch) {
  const next = { ...appearance };
  for (const [key, value] of Object.entries(patch)) {
    if (value === null || value === undefined) continue;
    next[key] = MERGED.has(key) ? { ...appearance[key], ...value } : value;
  }
  return next;
}

/** Answers the session, the role and `/v1/me/appearance`; every other API call gets an empty 404. */
export async function mockApi(context, initial = {}) {
  const server = { appearance: { ...DEFAULTS, ...initial }, revision: 1, patches: [], delay: 0 };
  const answer = (route) =>
    json(route, { ...server.appearance, revision: server.revision, updated_at: "2026-12-21T00:00:00Z" });
  await context.route("**/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === "/v1/auth/refresh")
      return json(route, { access_token: "token", expires_in: 900, token_type: "bearer" });
    if (path === "/v1/me") return json(route, ME);
    if (path === "/v1/access/role")
      return json(route, { role: "supplier", roles: ["supplier", "store"], home: "/app/dashboard" });
    if (path !== "/v1/me/appearance") return json(route, { error: { code: "not_found" } }, 404);
    if (server.delay) await new Promise((resolve) => setTimeout(resolve, server.delay));
    if (request.method() === "PATCH") {
      const patch = request.postDataJSON();
      server.patches.push(patch);
      server.appearance = merge(server.appearance, patch);
      server.revision += 1;
    } else if (request.method() === "DELETE") {
      server.appearance = { ...DEFAULTS };
      server.revision += 1;
    }
    return answer(route);
  });
  return server;
}
