// Все экраны кабинета по ролям; id в адресах — те, что отдаёт sample.mjs.
const ID = "00000000-0000-4000-8000-000000000001";

const WORK_TOOLS = [
  "calendar",
  "file-manager",
  `file-manager/folders/${ID}`,
  "kanban",
  "whiteboards",
  "meetings",
  "meetings?view=notes",
  `meetings/notes/${ID}`,
  "messages",
  "mail",
  "inbox",
  "support",
  "upgrade",
];

const under = (base, screens) => screens.map((screen) => `${base}/${screen}`);

export const SCREENS = {
  supplier: under("/app", ["dashboard", "products", "orders", "stores", ...WORK_TOOLS]),
  store: under("/store", ["dashboard", "products", "orders", "my-products", "sales", "suppliers", ...WORK_TOOLS]),
  admin: under("/admin", [
    "dashboard",
    "ai-models",
    "plans",
    "livekit",
    "support",
    "complaints",
    "users",
    `users/${ID}`,
  ]),
  guest: [
    "/app/login",
    `/app/share/${ID}`,
    "/app/invoice-unavailable",
    "/unauthorized",
    "/app/nowhere",
    `/app/meet/${ID}`,
  ],
};
